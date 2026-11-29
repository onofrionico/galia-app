"""Ventas de Fudo (PedidosYa) en el arqueo: asignación a la caja abierta, totales por sesión y sincronización.

Solo ventas con source='fudo'. Una venta se asigna únicamente a una sesión abierta (nunca a una cerrada), así un
arqueo cerrado no cambia. Todas las fechas se comparan en UTC sin zona, como se guardan las sesiones de caja.
"""
from datetime import datetime
from decimal import Decimal

import pytz

from app.extensions import db
from app.models import SalePayment
from app.models.pos import CashRegister, CashSession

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
