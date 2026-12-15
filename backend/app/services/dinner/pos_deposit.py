"""La noche de la cena: aplicar la seña pagada online como un pago ya hecho de la venta del POS.

El pago de seña no pertenece a ninguna caja (cash_session_id = NULL): el arqueo no lo espera.
"""
from sqlalchemy import func, or_

from app.extensions import db
from app.models.dinner import DinnerReservation
from app.services.dinner.errors import DinnerError
from app.services.pos import audit
from app.services.pos.common import load_sale, now, parse_id, recalc

MAX_RESULTS = 10


def _row(reservation):
    return {'id': reservation.id, 'code': reservation.code, 'name': reservation.name, 'phone': reservation.phone,
            'slot': reservation.slot.label, 'guests_count': reservation.guests_count,
            'deposit': float(reservation.deposit), 'total': float(reservation.total)}


def search(q):
    text = (q or '').strip() if isinstance(q, str) else ''
    if len(text) < 2:
        return []
    like = f'%{text.lower()}%'
    digits = ''.join(ch for ch in text if ch.isdigit())
    filters = [func.lower(DinnerReservation.code).like(like), func.lower(DinnerReservation.name).like(like)]
    if len(digits) >= 4:
        filters.append(DinnerReservation.phone.like(f'%{digits}%'))
    # Las cargadas a mano sin seña no tienen nada para aplicar: se cobran enteras con la venta.
    rows = DinnerReservation.query.filter(DinnerReservation.status == 'confirmada', DinnerReservation.deposit > 0,
                                          DinnerReservation.applied_payment_id.is_(None), or_(*filters)) \
        .order_by(DinnerReservation.name).limit(MAX_RESULTS).all()
    return [_row(r) for r in rows]


def reservation_for_payment(payment_id):
    return DinnerReservation.query.filter_by(applied_payment_id=payment_id).first()


def release(reservation):
    """El pago de la seña se anuló en el POS: la seña vuelve a quedar disponible. No hace commit."""
    reservation.applied_payment_id = None


def apply(user, sale_id, reservation_id):
    # Import tardío: payment_service importa este módulo para el gancho de anulación.
    from app.services.pos import payment_service, sale_service

    sale = load_sale(sale_id)
    reservation = DinnerReservation.query.filter_by(id=parse_id(reservation_id, 'La reserva')) \
        .with_for_update().populate_existing().first()
    if reservation is None:
        raise DinnerError('La reserva no existe', 404)
    if reservation.status != 'confirmada':
        raise DinnerError('Solo se aplica la seña de una reserva confirmada', 409)
    if reservation.applied_payment_id is not None:
        raise DinnerError('La seña de esa reserva ya se aplicó', 409)
    if reservation.deposit <= 0:
        raise DinnerError('Esa reserva no tiene seña: se cobra entera en la venta', 409)
    method = reservation.event.deposit_payment_method
    if method is None:
        raise DinnerError('Falta configurar el medio de pago de la seña', 409)
    if sale.status == 'open' and sale.sale_type == 'counter':
        sale_service.confirm_pending(sale, user)
        recalc(sale)
        if any(i.status == 'confirmed' for i in sale.items):
            sale.status = 'billing'
            sale.billing_at = now()
            audit.record(sale, user, 'bill_requested', total=sale.total)
    elif sale.status != 'billing':
        raise DinnerError('Pedí la cuenta antes de aplicar la seña', 409)
    if not any(i.status == 'confirmed' for i in sale.items):
        raise DinnerError('La venta no tiene ítems para cobrar', 409)
    if reservation.deposit > sale.balance:
        raise DinnerError('La seña supera el saldo de la venta', 409)
    payment = payment_service.append_payment(user, sale, method, reservation.deposit, cash_session_id=None,
                                             mp_payment_id=reservation.mp_payment_id)
    db.session.flush()
    reservation.applied_payment_id = payment.id
    audit.record(sale, user, 'dinner_deposit_applied', payment_id=payment.id, reservation=reservation.code)
    db.session.commit()
    return sale
