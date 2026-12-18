"""Cobro con gift card en el POS: el saldo de la tarjeta se usa como un pago más de la venta.

No es un descuento: la plata entró cuando se vendió la tarjeta, y la venta en la que se consume se cobra completa.
Una tarjeta se puede usar en varias compras hasta agotar el saldo; si el saldo no alcanza, el resto se cobra con
otro medio. No hay vuelto."""
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.gift_cards import GiftCard, GiftCardMovement
from app.models.pos import PaymentMethod, PosPayment
from app.services.gift_cards import ledger
from app.services.pos import audit, pricing
from app.services.pos.common import MAX_MONEY, load_sale, now
from app.services.pos.errors import PosError, bad_request, not_found
from app.services.pos.payment_service import append_payment, prepare_for_payment
from app.services.vouchers.codes import format_code, normalize_code
from app.utils.timezone_utils import get_current_date_argentina
from app.utils.validation import clean_str, parse_decimal

INVALID_CODE = 'Código de gift card inválido'


def gift_card_method():
    """El medio de pago Gift card (activo), o error si no existe o lo desactivaron."""
    method = (PaymentMethod.query.filter_by(is_gift_card=True).order_by(PaymentMethod.id).first())
    if method is None or not method.is_active:
        raise PosError('El medio de pago Gift card no está activo; activalo en la configuración del POS')
    return method


def _day(value):
    return value.strftime('%d/%m/%Y')


def find_by_code(code):
    normalized = normalize_code(code, ledger.PREFIX)
    card = GiftCard.query.filter_by(code=normalized).first() if normalized else None
    if card is None:
        raise not_found(INVALID_CODE)
    return card


def ensure_usable(card, card_balance, today):
    """Rechaza con un mensaje claro una tarjeta que no se puede usar para pagar."""
    state = ledger.status(card, card_balance, today)
    if state == 'voided':
        raise PosError('Esa gift card fue anulada')
    if state == 'inactive':
        raise PosError('Esa gift card todavía no está habilitada: cargale el monto al venderla')
    if state == 'expired':
        raise PosError(f'Esa gift card venció el {_day(card.expires_at)}')
    if state == 'depleted':
        raise PosError('Esa gift card no tiene saldo')


def _existing_payment(request_id, sale_id):
    payment = PosPayment.query.filter_by(client_request_id=request_id).first()
    if payment is not None and payment.sale_id != sale_id:
        raise PosError('Ese identificador de pago ya se usó en otra venta')
    return payment


def pay_with_gift_card(user, sale_id, code, amount, client_request_id=None):
    if client_request_id is not None and not isinstance(client_request_id, str):
        raise bad_request('El identificador del pago es inválido')
    request_id = clean_str(client_request_id, 64)
    sale = load_sale(sale_id)
    if request_id is not None and _existing_payment(request_id, sale_id) is not None:
        db.session.commit()  # reintento de un cobro que ya entró: libera el lock y devuelve la venta
        return sale
    if sale.is_practice:
        raise PosError('No se cobra con gift card en una venta de práctica')
    prepare_for_payment(user, sale)
    method = gift_card_method()
    found = find_by_code(code)
    card = ledger.lock_card(found.id)
    available = ledger.balance(card.id)
    ensure_usable(card, available, get_current_date_argentina())
    try:
        amount = pricing.money(parse_decimal(amount, 'El monto', minimum=Decimal('0.01'), maximum=MAX_MONEY))
    except ValueError as exc:
        raise bad_request(str(exc))
    if amount > available:
        raise bad_request(f'La gift card tiene {pricing.money(available)} de saldo')
    if amount > sale.balance:
        raise bad_request(f'El monto supera el saldo de la venta ({sale.balance})')
    try:
        payment = append_payment(user, sale, method, amount, cash_session_id=None, client_request_id=request_id)
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise PosError('Ese cobro ya se registró; actualizá la venta')
    db.session.add(GiftCardMovement(gift_card_id=card.id, kind='redeem', amount=-amount, pos_payment_id=payment.id,
                                    pos_sale_id=sale.id, user_id=user.id, created_at=now()))
    audit.record(sale, user, 'gift_card_redeemed', payment_id=payment.id, gift_card_id=card.id,
                 code=format_code(card.code, ledger.PREFIX), amount=amount, balance_after=available - amount)
    db.session.commit()
    return sale
