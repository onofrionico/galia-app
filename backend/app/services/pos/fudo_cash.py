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
