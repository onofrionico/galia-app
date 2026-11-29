"""Ventas de Fudo (PedidosYa) en el arqueo: asignación a la caja abierta, totales por sesión y sincronización.

Solo ventas con source='fudo'. Una venta se asigna únicamente a una sesión abierta (nunca a una cerrada), así un
arqueo cerrado no cambia. Todas las fechas se comparan en UTC sin zona, como se guardan las sesiones de caja.
"""
from collections import namedtuple
import logging
from datetime import datetime, timedelta
from decimal import Decimal

import pytz
from sqlalchemy import func

from app.extensions import db
from app.models import SalePayment
from app.models.pos import CashRegister, CashSession
from app.utils.fudo_client import FudoClient

logger = logging.getLogger(__name__)

ZERO = Decimal('0')


def to_utc_naive(value):
    if value is None:
        return None
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(pytz.utc).replace(tzinfo=None)
    return value


def target_session(cerrada_utc):
    """Sesión abierta (no de práctica) que cubre `cerrada_utc`. Con varias, la caja que recibe Fudo o la primera."""
    if cerrada_utc is None:
        return None
    sessions = (CashSession.query.join(CashRegister, CashSession.register_id == CashRegister.id)
                .filter(CashSession.status == 'open', CashSession.is_practice.is_(False),
                        CashSession.opened_at <= cerrada_utc)
                .order_by(CashRegister.receives_fudo.desc(), CashRegister.position, CashRegister.id).all())
    return sessions[0] if sessions else None


def _in_closed_session(sale):
    if sale.cash_session_id is None:
        return False
    session = db.session.get(CashSession, sale.cash_session_id)
    return session is not None and session.status != 'open'


def link_sale(sale, payments):
    """Actualiza los pagos y la caja de una venta de Fudo. Una venta de una sesión cerrada no se toca."""
    if sale.source != 'fudo' or _in_closed_session(sale):
        return
    sale.payments = [SalePayment(method_name=p['method_name'], amount=p['amount']) for p in payments]
    paid = sum((Decimal(str(p['amount'])) for p in payments), ZERO)
    if sale.estado != 'Cerrada' or paid <= 0:
        sale.cash_session_id = None
        return
    if sale.cash_session_id is None:
        session = target_session(to_utc_naive(sale.cerrada))
        sale.cash_session_id = session.id if session else None


def _unassigned_query():
    from app.models import Sale
    return Sale.query.filter(Sale.source == 'fudo', Sale.estado == 'Cerrada', Sale.cash_session_id.is_(None))


def _paid(sale):
    return sum((p.amount for p in sale.payments), ZERO)


def take_unassigned_fudo(session, since):
    """Asigna a una sesión abierta con hora anterior las ventas de Fudo sin caja cerradas desde `since`."""
    from app.models import Sale
    if session.is_practice:
        return {'fudo_taken': 0, 'fudo_total': ZERO.quantize(Decimal('0.01'))}
    sales = [s for s in _unassigned_query().filter(Sale.cerrada >= since).all() if _paid(s) > 0]
    for sale in sales:
        sale.cash_session_id = session.id
    total = sum((_paid(s) for s in sales), ZERO)
    return {'fudo_taken': len(sales), 'fudo_total': total.quantize(Decimal('0.01'))}


def unassigned_fudo_sales(start, end):
    """Pagos de ventas de Fudo sin caja cerradas en [start, end), con la forma de `unassigned_payments`."""
    from app.models import Sale
    sales = (_unassigned_query().filter(Sale.cerrada >= start, Sale.cerrada < end)
             .order_by(Sale.cerrada, Sale.id).all())
    rows = []
    for sale in sales:
        for payment in sale.payments:
            rows.append({
                'id': f'fudo-{payment.id}', 'source': 'fudo', 'sale_id': sale.id, 'sale_number': sale.external_id,
                'table': sale.tipo_venta, 'method_name': payment.method_name, 'amount': float(payment.amount),
                'created_by': None, 'created_at': to_utc_naive(sale.cerrada).isoformat(), 'cancelled': False,
            })
    return rows


FudoLine = namedtuple('FudoLine', 'method_name count amount payment_method_id payment_method_name')


def session_fudo_lines(session_id):
    """Ventas de Fudo de la sesión agrupadas por medio de Fudo, con el medio de Galia al que se suman (o None)."""
    from app.models import FudoPaymentMethodMap, PaymentMethod, Sale
    rows = (db.session.query(SalePayment.method_name, func.count(func.distinct(SalePayment.sale_id)),
                             func.sum(SalePayment.amount))
            .join(Sale, SalePayment.sale_id == Sale.id)
            .filter(Sale.cash_session_id == session_id, Sale.source == 'fudo', Sale.estado == 'Cerrada')
            .group_by(SalePayment.method_name).order_by(SalePayment.method_name).all())
    maps = {m.fudo_name: m for m in FudoPaymentMethodMap.query.filter(
        FudoPaymentMethodMap.fudo_name.in_([r[0] for r in rows])).all()} if rows else {}
    lines = []
    for name, count, amount in rows:
        mapped = maps.get(name)
        method = db.session.get(PaymentMethod, mapped.payment_method_id) if mapped and mapped.payment_method_id \
            else None
        lines.append(FudoLine(name, int(count), Decimal(str(amount or 0)).quantize(Decimal('0.01')),
                              method.id if method else None, method.name if method else None))
    return lines


def fudo_by_method(lines):
    """{payment_method_id: monto} de las líneas mapeadas."""
    totals = {}
    for line in lines:
        if line.payment_method_id is not None:
            totals[line.payment_method_id] = totals.get(line.payment_method_id, ZERO) + line.amount
    return totals


def unmapped_names(lines):
    """Medios de Fudo de la sesión sin fila de mapeo (los configurados como informativos no cuentan)."""
    from app.models import FudoPaymentMethodMap
    names = [line.method_name for line in lines]
    known = {m.fudo_name for m in FudoPaymentMethodMap.query.filter(FudoPaymentMethodMap.fudo_name.in_(names))} \
        if names else set()
    return [name for name in names if name not in known]


SYNC_LOOKBACK = timedelta(hours=12)  # cubre ventas abiertas en Fudo antes de la apertura de la caja
SYNC_ERROR = 'No se pudieron traer las ventas de Fudo'


def sync_session(session, client_factory=None, timeout=15):
    """Trae de Fudo las ventas (cerradas y canceladas) del turno de una caja abierta y las asigna. No lanza si
    Fudo falla: devuelve ok=False con el error, para que el cierre siga."""
    from app.services import cutover
    from app.services.pos.common import now
    from app.services.pos.errors import PosError
    from app.services.sales_sync_service import apply_fudo_sales

    if session.status != 'open':
        raise PosError('La caja no está abierta')
    result = {'ok': False, 'imported': 0, 'updated': 0, 'synced_at': None, 'error': None}
    if cutover.fudo_off():
        result['error'] = 'Fudo está apagado'
        return result
    factory = client_factory or FudoClient
    start = (session.opened_at - SYNC_LOOKBACK).strftime('%Y-%m-%dT%H:%M:%SZ')
    end = now().strftime('%Y-%m-%dT%H:%M:%SZ')
    try:
        client = factory(timeout=timeout)
        payload = client.get_all_sales_with_included(start_date=start, end_date=end, states=('CLOSED', 'CANCELED'))
        applied = apply_fudo_sales(payload, update_existing=True)
        session.fudo_synced_at = now()
        db.session.commit()
    except Exception:  # Fudo caído, lento o sin credenciales: el cierre sigue con un aviso
        db.session.rollback()
        logger.exception('No se pudieron traer las ventas de Fudo para la caja %s', session.id)
        result['error'] = SYNC_ERROR
        return result
    result.update(ok=True, imported=applied['imported'], updated=applied['updated'],
                  synced_at=session.fudo_synced_at.isoformat())
    return result


REGISTER_EVENT = '__register__'


def _event(fudo_name, old, new, user):
    from app.models import FudoPaymentMethodMapEvent
    db.session.add(FudoPaymentMethodMapEvent(fudo_name=fudo_name, old_value=old, new_value=new, user_id=user.id))


def list_maps():
    """Mapeos configurados más los medios vistos en ventas de Fudo que todavía no tienen fila."""
    from app.models import FudoPaymentMethodMap, PaymentMethod, Sale
    maps = {m.fudo_name: m for m in FudoPaymentMethodMap.query.all()}
    seen = {row[0] for row in db.session.query(SalePayment.method_name).distinct()}
    seen |= {row[0] for row in db.session.query(Sale.medio_pago)
             .filter(Sale.source == 'fudo', Sale.medio_pago.isnot(None), Sale.medio_pago != 'Mixto').distinct()}
    rows = []
    for name in sorted(set(maps) | seen, key=str.lower):
        mapped = maps.get(name)
        method = mapped.payment_method if mapped else None
        rows.append({'fudo_name': name, 'configured': mapped is not None,
                     'payment_method_id': method.id if method else None,
                     'payment_method_name': method.name if method else None,
                     'updated_at': mapped.updated_at.isoformat() if mapped else None})
    methods = PaymentMethod.query.order_by(PaymentMethod.position, PaymentMethod.id).all()
    registers = CashRegister.query.order_by(CashRegister.position, CashRegister.id).all()
    return {'maps': rows,
            'payment_methods': [{'id': m.id, 'name': m.name, 'is_active': m.is_active} for m in methods],
            'registers': [{'id': r.id, 'name': r.name, 'receives_fudo': bool(r.receives_fudo)} for r in registers]}


def set_map(user, fudo_name, payment_method_id):
    from app.models import FudoPaymentMethodMap, PaymentMethod
    from app.services.pos.common import now
    from app.services.pos.errors import bad_request
    name = (fudo_name or '').strip()[:100] if isinstance(fudo_name, str) else ''
    if not name or name == REGISTER_EVENT:
        raise bad_request('Indicá el medio de pago de Fudo')
    if payment_method_id is not None and (not isinstance(payment_method_id, int)
                                          or db.session.get(PaymentMethod, payment_method_id) is None):
        raise bad_request('El medio de pago de Galia no existe')
    mapped = FudoPaymentMethodMap.query.filter_by(fudo_name=name).first()
    old = mapped.payment_method_id if mapped else None
    if mapped is None:
        mapped = FudoPaymentMethodMap(fudo_name=name)
        db.session.add(mapped)
    elif old == payment_method_id:
        return
    mapped.payment_method_id = payment_method_id
    mapped.updated_by, mapped.updated_at = user.id, now()
    _event(name, old, payment_method_id, user)
    db.session.commit()


def set_receiving_register(user, register_id):
    from app.services.pos.errors import bad_request
    register = db.session.get(CashRegister, register_id) if isinstance(register_id, int) else None
    if register is None:
        raise bad_request('La caja no existe')
    previous = CashRegister.query.filter_by(receives_fudo=True).all()
    old = previous[0].id if previous else None
    if old == register.id and len(previous) == 1:
        return
    for other in previous:
        other.receives_fudo = False
    register.receives_fudo = True
    _event(REGISTER_EVENT, old, register.id, user)
    db.session.commit()


def map_history(limit=100):
    from app.models import FudoPaymentMethodMapEvent
    events = (FudoPaymentMethodMapEvent.query.order_by(FudoPaymentMethodMapEvent.id.desc()).limit(limit).all())
    return [{'id': e.id, 'fudo_name': e.fudo_name, 'old_value': e.old_value, 'new_value': e.new_value,
             'user': e.user.email if e.user else None, 'created_at': e.created_at.isoformat()} for e in events]
