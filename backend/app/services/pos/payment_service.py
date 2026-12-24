"""Cobros y cierre de ventas del POS."""
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.pos import PaymentMethod, PosPayment
from app.services.fiscal import guard
from app.services.pos import audit, pricing, projection
from app.services.pos.cancel_reasons import resolve_reason
from app.services.pos.cash_service import current_session_id
from app.services.pos.closing import close_sale_rows
from app.services.loyalty import wallet
from app.services.dinner import pos_deposit as dinner_deposit
from app.services.gift_cards import ledger as gift_card_ledger
from app.services.pos.common import (MAX_MONEY, active_payments, load_sale, now, parse_id, recalc)
from app.services.pos.errors import PosError, bad_request, not_found
from app.services.pos.sale_service import confirm_pending
from app.utils.validation import clean_str, parse_decimal


def _existing_payment(client_request_id, sale_id):
    payment = PosPayment.query.filter_by(client_request_id=client_request_id).first()
    if payment is not None and payment.sale_id != sale_id:
        raise PosError('Ese identificador de pago ya se usó en otra venta')
    return payment


def prepare_for_payment(user, sale):
    """Deja la venta (bloqueada) lista para recibir un pago: una de mostrador abierta pasa a cobro. No hace commit."""
    if sale.status == 'open' and sale.sale_type == 'counter':
        confirm_pending(sale, user)
        recalc(sale)
        if any(i.status == 'confirmed' for i in sale.items):
            sale.status = 'billing'
            sale.billing_at = now()
            audit.record(sale, user, 'bill_requested', total=sale.total)
    elif sale.status != 'billing':
        raise PosError('Pedí la cuenta antes de cobrar')
    if not any(i.status == 'confirmed' for i in sale.items):
        raise PosError('La venta no tiene ítems para cobrar')


def add_payment(user, sale_id, payment_method_id, amount, tendered=None, client_request_id=None):
    if client_request_id is not None and not isinstance(client_request_id, str):
        raise bad_request('El identificador del pago es inválido')
    request_id = clean_str(client_request_id, 64)
    if request_id is not None and _existing_payment(request_id, sale_id) is not None:
        sale = load_sale(sale_id)
        db.session.commit()  # libera el lock de la fila
        return sale
    sale = load_sale(sale_id)
    if request_id is not None and _existing_payment(request_id, sale_id) is not None:
        db.session.commit()  # libera el lock de la fila
        return sale
    prepare_for_payment(user, sale)
    method = db.session.get(PaymentMethod, parse_id(payment_method_id, 'El medio de pago'))
    if method is None or not method.is_active:
        raise bad_request('El medio de pago no existe')
    if method.is_gift_card:
        raise bad_request('Para cobrar con gift card, ingresá el código de la tarjeta')
    amount = pricing.money(parse_decimal(amount, 'El monto', minimum=Decimal('0.01'), maximum=MAX_MONEY))
    if amount > sale.balance:
        raise bad_request(f'El monto supera el saldo de {sale.balance}')
    change = None
    if tendered is not None:
        if method.kind != 'cash':
            raise bad_request('El vuelto solo aplica a pagos en efectivo')
        tendered = pricing.money(parse_decimal(tendered, 'El monto entregado', minimum=amount, maximum=MAX_MONEY))
        change = tendered - amount
    try:
        append_payment(user, sale, method, amount, cash_session_id=current_session_id(sale.is_practice),
                       tendered=tendered, change=change, client_request_id=request_id)
    except IntegrityError:
        db.session.rollback()
        if request_id is not None and _existing_payment(request_id, sale_id) is not None:
            sale = load_sale(sale_id)
            db.session.commit()
            return sale
        raise
    db.session.commit()
    return sale


def append_payment(user, sale, method, amount, *, cash_session_id, mp_payment_id=None, tendered=None, change=None,
                   client_request_id=None):
    """Agrega un pago ya validado a `sale` (bloqueada), recalcula y la cierra si quedó paga. No hace commit."""
    payment = PosPayment(payment_method_id=method.id, method_name=method.name, amount=amount, tendered=tendered,
                         change=change, client_request_id=client_request_id, created_by=user.id, created_at=now(),
                         cash_session_id=cash_session_id, mp_payment_id=mp_payment_id)
    sale.payments.append(payment)
    recalc(sale)
    audit.record(sale, user, 'payment_added', payment_id=payment.id, method=method.name, amount=amount,
                 tendered=tendered, change=change)
    if sale.paid_total >= sale.total:
        close_sale_rows(sale, user)
    return payment


def close_sale(user, sale_id):
    """Cierra una venta sin saldo (por ejemplo, total 0 por descuentos)."""
    sale = load_sale(sale_id)
    if sale.status != 'billing':
        raise PosError('Pedí la cuenta antes de cerrar')
    if not any(i.status == 'confirmed' for i in sale.items):
        raise PosError('La venta no tiene ítems; anulala en lugar de cerrarla')
    if sale.balance > 0:
        raise PosError(f'La venta tiene saldo pendiente ({sale.balance})')
    close_sale_rows(sale, user)
    db.session.commit()
    return sale


def cancel_payment(user, payment_id, reason, reason_id=None):
    reason, reason_id = resolve_reason(reason_id, reason)
    payment = db.session.get(PosPayment, parse_id(payment_id, 'El pago'))
    if payment is None:
        raise not_found('El pago no existe')
    sale = load_sale(payment.sale_id)
    db.session.refresh(payment)
    if payment.cancelled_at is not None:
        raise PosError('El pago ya está anulado')
    guard.ensure_payment_can_be_cancelled(payment)
    if sale.status not in ('billing', 'closed'):
        raise PosError('Solo se anulan pagos de una venta en cobro o cerrada')
    payment.cancelled_at = now()
    payment.cancelled_by = user.id
    payment.cancel_reason = reason
    payment.cancel_reason_id = reason_id
    deposit = dinner_deposit.reservation_for_payment(payment.id)
    gift = gift_card_ledger.reverse_for_payment(payment, user)
    # Una seña de reserva o un pago con gift card no entró por ninguna caja: su anulación tampoco sale de una.
    outside = deposit is not None or gift is not None
    payment.cancel_cash_session_id = None if outside else current_session_id(sale.is_practice)
    if deposit is not None:
        dinner_deposit.release(deposit)
    was_closed = sale.status == 'closed'
    if was_closed:
        projection.unproject(sale)
        wallet.reverse_sale_credits(sale, user)
        sale.status = 'billing'
        sale.closed_at = None
        sale.closed_by = None
    recalc(sale)
    audit.record(sale, user, 'payment_cancelled', payment_id=payment.id, amount=payment.amount, reason=reason,
                 reason_id=reason_id)
    if was_closed:
        audit.record(sale, user, 'reopened', reason='payment_cancelled', payment_id=payment.id)
    db.session.commit()
    return sale


CHANGE_REASON = 'Cambio de medio de pago'


def change_payment_method(user, payment_id, payment_method_id):
    """Corrige el medio de un pago de una venta cerrada sin reabrirla.

    El pago queda anulado y se crea otro igual con el medio nuevo, los dos en la caja abierta (igual que anular y
    volver a cobrar: una caja ya cerrada no se toca). Si es la misma caja del cobro, el esperado pasa de un medio
    al otro. La venta sigue cerrada y su fila en
    `sales` toma el medio nuevo. No se puede con pagos facturados, señas de reserva, gift cards ni cobros de
    Mercado Pago (esos se anulan o devuelven por su lado).
    """
    payment = db.session.get(PosPayment, parse_id(payment_id, 'El pago'))
    if payment is None:
        raise not_found('El pago no existe')
    sale = load_sale(payment.sale_id)
    db.session.refresh(payment)
    if payment.cancelled_at is not None:
        raise PosError('El pago ya está anulado')
    if sale.status != 'closed':
        raise PosError('Solo se cambia el medio de pago de una venta cerrada; si está en cobro, anulá el pago')
    method = db.session.get(PaymentMethod, parse_id(payment_method_id, 'El medio de pago'))
    if method is None or not method.is_active:
        raise bad_request('El medio de pago no existe')
    if method.id == payment.payment_method_id:
        raise bad_request('El pago ya está con ese medio')
    old_method = db.session.get(PaymentMethod, payment.payment_method_id)
    if method.is_gift_card or (old_method is not None and old_method.is_gift_card):
        raise PosError('Los pagos con gift card no se cambian de medio')
    if payment.mp_payment_id is not None:
        raise PosError('Es un cobro de Mercado Pago: si no corresponde, anulalo con la devolución')
    if dinner_deposit.reservation_for_payment(payment.id) is not None:
        raise PosError('Es la seña de una reserva: no se cambia de medio')
    guard.ensure_payment_can_be_cancelled(payment)
    at = now()
    session_id = current_session_id(sale.is_practice)
    payment.cancelled_at = at
    payment.cancelled_by = user.id
    payment.cancel_reason = CHANGE_REASON
    payment.cancel_cash_session_id = session_id
    new = PosPayment(payment_method_id=method.id, method_name=method.name, amount=payment.amount,
                     created_by=user.id, created_at=at, cash_session_id=session_id)
    sale.payments.append(new)
    recalc(sale)
    db.session.flush()
    projection.refresh_payment_method(sale)
    audit.record(sale, user, 'payment_method_changed', payment_id=payment.id, new_payment_id=new.id,
                 amount=payment.amount, method_from=payment.method_name, method_to=method.name)
    db.session.commit()
    return sale
