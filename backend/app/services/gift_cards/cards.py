"""Gift cards: tandas para imprimir, habilitación con monto al venderlas, anulación y consultas."""
from datetime import date, datetime
from decimal import Decimal

from app.extensions import db
from app.models import User
from app.models.gift_cards import GiftCard, GiftCardBatch, GiftCardMovement
from app.models.pos import PaymentMethod
from app.services.gift_cards import invoicing, ledger
from app.services.pos import pricing
from app.services.pos.cash_service import record_gift_card_sale
from app.services.pos.common import now, parse_id
from app.services.pos.errors import PosError, bad_request, not_found
from app.services.vouchers.codes import format_code, generate_code
from app.utils.timezone_utils import get_current_date_argentina
from app.utils.validation import clean_str, parse_decimal

MAX_BATCH_QUANTITY = 500  # tope de seguridad por tanda
MAX_AMOUNT = Decimal('100000000')  # Numeric(12, 2) con margen
STATUSES = ('inactive', 'active', 'depleted', 'expired', 'voided')


def _text(value, label, max_len, required=False):
    try:
        text = clean_str(value, max_len)
    except ValueError as exc:
        raise bad_request(f'{label}: {exc}')
    if required and not text:
        raise bad_request(f'{label} es obligatorio')
    return text


def _code(card):
    return format_code(card.code, ledger.PREFIX)


def _unique_codes(quantity):
    codes = set()
    while len(codes) < quantity:
        codes |= {generate_code() for _ in range(quantity - len(codes))}
        taken = {c for (c,) in db.session.query(GiftCard.code).filter(GiftCard.code.in_(codes)).all()}
        codes -= taken
    return sorted(codes)


def _load(card_id):
    card = db.session.get(GiftCard, card_id)
    if card is None:
        raise not_found('La gift card no existe')
    return card


# Tandas

def create_batch(user, data):
    name = _text(data.get('name'), 'El nombre', 100, required=True)
    quantity = data.get('quantity')
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= MAX_BATCH_QUANTITY:
        raise bad_request(f'La cantidad tiene que ser un entero entre 1 y {MAX_BATCH_QUANTITY}')
    batch = GiftCardBatch(name=name, quantity=quantity, terms=_text(data.get('terms'), 'Las condiciones', 2000),
                          created_by=user.id, created_at=datetime.utcnow())
    db.session.add(batch)
    db.session.flush()
    for code in _unique_codes(quantity):
        db.session.add(GiftCard(batch_id=batch.id, code=code))
    db.session.commit()
    return batch


def _redeemed_by_card(card_ids):
    """{card_id: monto consumido neto (consumos − reversiones)}."""
    if not card_ids:
        return {}
    rows = (db.session.query(GiftCardMovement.gift_card_id, db.func.sum(GiftCardMovement.amount))
            .filter(GiftCardMovement.gift_card_id.in_(card_ids),
                    GiftCardMovement.kind.in_(('redeem', 'redeem_reversal')))
            .group_by(GiftCardMovement.gift_card_id).all())
    return {card_id: -Decimal(str(total or 0)) for card_id, total in rows}


def card_to_dict(card, card_balance, today, redeemed=None, methods=None, invoices=None):
    method = (methods or {}).get(card.payment_method_id) if card.payment_method_id else None
    invoice = (invoices if invoices is not None else invoicing.invoice_states([card]))[card.id]
    return {
        'id': card.id, 'batch_id': card.batch_id, 'batch_name': card.batch.name,
        'code': _code(card), 'code_raw': card.code,
        'status': ledger.status(card, card_balance, today),
        'balance': float(card_balance), 'initial_amount': float(card.initial_amount) if card.initial_amount else None,
        'redeemed': float(redeemed or 0),
        'activated_at': card.activated_at.isoformat() if card.activated_at else None,
        'payment_method': method.name if method else None,
        'expires_at': card.expires_at.isoformat() if card.expires_at else None,
        'note': card.note, 'void_reason': card.void_reason,
        'invoice_state': invoice['state'], 'invoice_label': invoice['label'],
    }


def _methods_by_id():
    return {m.id: m for m in PaymentMethod.query.all()}


def _summary(batch, cards, today, balances, redeemed):
    counts = {state: 0 for state in STATUSES}
    loaded = outstanding = used = expired = voided = Decimal('0')
    sold = 0
    for card in cards:
        card_balance = balances.get(card.id, Decimal('0'))
        state = ledger.status(card, card_balance, today)
        counts[state] += 1
        if card.initial_amount is not None:
            sold += 1
            loaded += card.initial_amount
        used += redeemed.get(card.id, Decimal('0'))
        if state == 'active':
            outstanding += card_balance
        elif state == 'expired':
            expired += max(card_balance, Decimal('0'))
        elif state == 'voided':
            voided += max(card_balance, Decimal('0'))
    # vendido = consumido + saldo pendiente + saldo vencido + saldo anulado
    return {'id': batch.id, 'name': batch.name, 'terms': batch.terms, 'created_at': batch.created_at.isoformat(),
            'issued': len(cards), 'sold': sold, **counts, 'loaded_total': float(loaded), 'redeemed_total': float(used),
            'outstanding': float(outstanding), 'expired_balance': float(expired), 'voided_balance': float(voided)}


TOTAL_KEYS = ('issued', 'sold', *STATUSES, 'loaded_total', 'redeemed_total', 'outstanding', 'expired_balance',
              'voided_balance')


def totals():
    """Resumen de todas las tandas: cuánto se vendió, cuánto se canjeó y cuánto saldo queda dando vueltas."""
    result = {key: 0 for key in TOTAL_KEYS}
    for batch in list_batches():
        for key in TOTAL_KEYS:
            result[key] += batch[key]
    for key in ('loaded_total', 'redeemed_total', 'outstanding', 'expired_balance', 'voided_balance'):
        result[key] = round(result[key], 2)
    return result


def batch_detail(batch_id):
    batch = db.session.get(GiftCardBatch, batch_id)
    if batch is None:
        raise not_found('La tanda no existe')
    ids = [c.id for c in batch.cards]
    balances, redeemed, today = ledger.balances(ids), _redeemed_by_card(ids), get_current_date_argentina()
    methods, invoices = _methods_by_id(), invoicing.invoice_states(batch.cards)
    return {**_summary(batch, batch.cards, today, balances, redeemed),
            'cards': [card_to_dict(c, balances.get(c.id, Decimal('0')), today, redeemed.get(c.id), methods, invoices)
                      for c in batch.cards]}


def list_batches():
    batches = GiftCardBatch.query.order_by(GiftCardBatch.id.desc()).all()
    ids = [c.id for b in batches for c in b.cards]
    balances, redeemed, today = ledger.balances(ids), _redeemed_by_card(ids), get_current_date_argentina()
    return [_summary(b, b.cards, today, balances, redeemed) for b in batches]


# Tarjetas

def _movement_to_dict(movement, users):
    sale = movement.sale
    user = users.get(movement.user_id)
    return {'id': movement.id, 'kind': movement.kind, 'amount': float(movement.amount),
            'sale_id': sale.id if sale else None, 'sale_number': sale.number if sale else None,
            'sale_date': sale.business_date.isoformat() if sale else None,
            'user': (user.email if user else None), 'created_at': movement.created_at.isoformat()}


def card_detail(card_id):
    card = _load(card_id)
    user_ids = {m.user_id for m in card.movements}
    users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    card_balance = ledger.balance(card.id)
    data = card_to_dict(card, card_balance, get_current_date_argentina(), _redeemed_by_card([card.id]).get(card.id),
                        _methods_by_id())
    data['movements'] = [_movement_to_dict(m, users) for m in card.movements]
    return data


def lookup(code):
    """Tarjeta por código, para habilitarla o consultar su saldo en caja."""
    from app.services.gift_cards.payments import find_by_code
    card = find_by_code(code)
    return card_to_dict(card, ledger.balance(card.id), get_current_date_argentina(),
                        _redeemed_by_card([card.id]).get(card.id), _methods_by_id())


def sale_methods():
    """Medios con los que se puede cobrar la venta de una gift card (todos los activos menos el propio)."""
    methods = (PaymentMethod.query.filter_by(is_active=True).filter(PaymentMethod.is_gift_card.is_(False))
               .order_by(PaymentMethod.position, PaymentMethod.id).all())
    return [{'id': m.id, 'name': m.name, 'kind': m.kind} for m in methods]


def _parse_expiry(raw):
    if raw in (None, ''):
        return None
    try:
        value = date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise bad_request('El vencimiento tiene que ser una fecha (AAAA-MM-DD)')
    if value < get_current_date_argentina():
        raise bad_request('El vencimiento no puede ser anterior a hoy')
    return value


def activate(user, card_id, data):
    """Habilita la tarjeta al venderla: le carga el monto y registra el cobro (en la caja abierta, si hay una)."""
    try:
        amount = pricing.money(parse_decimal(data.get('amount'), 'El monto', minimum=Decimal('0.01'),
                                             maximum=MAX_AMOUNT))
    except ValueError as exc:
        raise bad_request(str(exc))
    method = db.session.get(PaymentMethod, parse_id(data.get('payment_method_id'), 'El medio de cobro'))
    if method is None or not method.is_active or method.is_gift_card:
        raise bad_request('El medio de cobro no existe')
    expires_at = _parse_expiry(data.get('expires_at'))
    note = _text(data.get('note'), 'La nota', 255)
    _load(card_id)
    card = ledger.lock_card(card_id)
    if card.voided_at is not None:
        raise PosError('Esa gift card está anulada')
    if card.activated_at is not None:
        raise PosError('Esa gift card ya está habilitada')
    movement = record_gift_card_sale(user, method, amount, f'Venta de gift card {_code(card)}')
    card.activated_at = now()
    card.activated_by = user.id
    card.initial_amount = amount
    card.payment_method_id = method.id
    card.cash_movement_id = movement.id if movement is not None else None
    card.expires_at = expires_at
    card.note = note
    db.session.add(GiftCardMovement(gift_card_id=card.id, kind='load', amount=amount, user_id=user.id,
                                    created_at=now()))
    db.session.commit()
    return card


def void(user, card_id, reason):
    """Anula la tarjeta (perdida, rota, devuelta). Si tenía saldo, deja de poder usarse. No hay borrado."""
    reason = _text(reason, 'El motivo', 255, required=True)
    _load(card_id)
    card = ledger.lock_card(card_id)
    if card.voided_at is not None:
        raise PosError('La gift card ya está anulada')
    card.voided_at = now()
    card.voided_by = user.id
    card.void_reason = reason
    db.session.commit()
    return card
