"""Gift cards: tandas, habilitación con monto, cobro en el POS con el saldo, reversión y caja."""
from datetime import timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models.gift_cards import GiftCard, GiftCardMovement
from app.models.pos import CashMovement, PaymentMethod, PosPayment, PosSaleEvent
from app.services.gift_cards import cards, ledger, payments
from app.services.pos import cash_service, payment_service, sale_service
from app.services.pos.errors import PosError
from app.services.vouchers.codes import format_code
from app.utils.timezone_utils import get_current_date_argentina
from cash_helpers import make_register
from voucher_helpers import auth_headers, make_catalog, make_user, open_sale, pos_app  # noqa: F401

BASE = '/api/v1/gift-cards'


@pytest.fixture
def ctx(pos_app):
    admin = make_user('admin@test.com', role='admin')
    cashier = make_user('caja@test.com', modules=('POS', 'Anular', 'Cobrar'))
    cat = make_catalog()
    gift = PaymentMethod(name='Gift card', kind='other', position=9, is_gift_card=True)
    db.session.add(gift)
    db.session.commit()
    return admin, cashier, cat, gift


def _batch(admin, quantity=3):
    return cards.create_batch(admin, {'name': 'Navidad', 'quantity': quantity, 'terms': 'Consumo en el local'})


def _code(card):
    return format_code(card.code, ledger.PREFIX)


def _active_card(admin, cat, amount='5000', **extra):
    card = _batch(admin).cards[0]
    cards.activate(admin, card.id, {'amount': amount, 'payment_method_id': cat.debito.id, **extra})
    return db.session.get(GiftCard, card.id)


def _status(card):
    return ledger.status(card, ledger.balance(card.id), get_current_date_argentina())


# Tandas y habilitación

def test_batch_cards_start_inactive_with_unique_codes(ctx):
    admin, _cashier, _cat, _gift = ctx
    batch = _batch(admin, quantity=5)
    assert len({c.code for c in batch.cards}) == 5
    detail = cards.batch_detail(batch.id)
    assert detail['inactive'] == 5 and detail['loaded_total'] == 0
    assert all(c['code'].startswith('GIFT-') and c['status'] == 'inactive' for c in detail['cards'])


def test_activate_loads_amount_and_records_method(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _active_card(admin, cat, amount='15000', note='Regalo para Ana')
    assert card.initial_amount == Decimal('15000') and card.payment_method_id == cat.debito.id
    assert ledger.balance(card.id) == Decimal('15000') and _status(card) == 'active'
    assert card.cash_movement_id is None  # no había caja abierta y no fue en efectivo
    assert cards.batch_detail(card.batch_id)['outstanding'] == 15000


def test_activate_twice_rejected(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _active_card(admin, cat)
    with pytest.raises(PosError, match='ya está habilitada'):
        cards.activate(admin, card.id, {'amount': '100', 'payment_method_id': cat.debito.id})


@pytest.mark.parametrize('amount', ['0', '-5', 'abc', None])
def test_activate_needs_positive_amount(ctx, amount):
    admin, _cashier, cat, _gift = ctx
    card = _batch(admin).cards[0]
    with pytest.raises(PosError) as error:
        cards.activate(admin, card.id, {'amount': amount, 'payment_method_id': cat.debito.id})
    assert error.value.status == 400


def test_activate_cannot_be_paid_with_a_gift_card(ctx):
    admin, _cashier, _cat, gift = ctx
    card = _batch(admin).cards[0]
    with pytest.raises(PosError, match='medio de cobro'):
        cards.activate(admin, card.id, {'amount': '100', 'payment_method_id': gift.id})


def test_activate_in_cash_needs_open_register(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _batch(admin).cards[0]
    with pytest.raises(PosError, match='caja abierta'):
        cards.activate(admin, card.id, {'amount': '100', 'payment_method_id': cat.efectivo.id})
    assert db.session.get(GiftCard, card.id).activated_at is None


def test_activate_in_cash_enters_the_open_register(ctx):
    admin, _cashier, cat, _gift = ctx
    session = cash_service.open_session(admin, make_register().id, 1000)
    card = _batch(admin).cards[0]
    cards.activate(admin, card.id, {'amount': '8000', 'payment_method_id': cat.efectivo.id})
    movement = CashMovement.query.filter_by(kind='deposit').one()
    assert movement.session_id == session.id and movement.amount == Decimal('8000')
    assert db.session.get(GiftCard, card.id).cash_movement_id == movement.id
    assert cash_service.session_summary(cash_service.load_session(session.id))['cash']['expected'] == 9000


def test_activate_by_card_is_expected_in_its_line(ctx):
    admin, _cashier, cat, _gift = ctx
    session = cash_service.open_session(admin, make_register().id, 0)
    _active_card(admin, cat, amount='3000')
    summary = cash_service.session_summary(cash_service.load_session(session.id))
    lines = {m['method_name']: m for m in summary['methods']}
    assert lines['Débito']['expected'] == 3000 and summary['cash']['expected'] == 0
    assert 'Gift card' not in lines


def test_activate_with_past_expiry_rejected(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _batch(admin).cards[0]
    yesterday = (get_current_date_argentina() - timedelta(days=1)).isoformat()
    with pytest.raises(PosError, match='anterior a hoy'):
        cards.activate(admin, card.id, {'amount': '100', 'payment_method_id': cat.debito.id, 'expires_at': yesterday})


# Cobro en el POS

def test_pay_uses_balance_as_a_payment(ctx):
    admin, cashier, cat, gift = ctx
    card = _active_card(admin, cat, amount='5000')
    sale = open_sale(cashier, cat)  # 3 × 900 = 2700
    sale = payments.pay_with_gift_card(cashier, sale.id, _code(card), '2700')
    assert sale.status == 'closed' and sale.total == Decimal('2700')  # no es un descuento
    payment = PosPayment.query.one()
    assert payment.payment_method_id == gift.id and payment.cash_session_id is None
    assert ledger.balance(card.id) == Decimal('2300') and _status(card) == 'active'
    assert PosSaleEvent.query.filter_by(sale_id=sale.id, event_type='gift_card_redeemed').count() == 1


def test_partial_balance_then_other_method(ctx):
    admin, cashier, cat, _gift = ctx
    card = _active_card(admin, cat, amount='1000')
    sale = open_sale(cashier, cat)
    sale = payments.pay_with_gift_card(cashier, sale.id, _code(card).lower(), '1000')
    assert sale.status == 'billing' and sale.balance == Decimal('1700')
    assert _status(card) == 'depleted'
    sale = payment_service.add_payment(cashier, sale.id, cat.efectivo.id, '1700')
    assert sale.status == 'closed'


def test_card_used_in_several_sales(ctx):
    admin, cashier, cat, _gift = ctx
    card = _active_card(admin, cat, amount='5000')
    for _ in range(2):
        sale = open_sale(cashier, cat, quantity=2)  # 1800
        payments.pay_with_gift_card(cashier, sale.id, _code(card), '1800')
    assert ledger.balance(card.id) == Decimal('1400')


def test_amount_over_card_balance_rejected(ctx):
    admin, cashier, cat, _gift = ctx
    card = _active_card(admin, cat, amount='1000')
    sale = open_sale(cashier, cat)
    with pytest.raises(PosError, match='de saldo'):
        payments.pay_with_gift_card(cashier, sale.id, _code(card), '1500')


def test_amount_over_sale_balance_rejected(ctx):
    admin, cashier, cat, _gift = ctx
    card = _active_card(admin, cat, amount='9000')
    sale = open_sale(cashier, cat)
    with pytest.raises(PosError, match='saldo de la venta'):
        payments.pay_with_gift_card(cashier, sale.id, _code(card), '3000')


@pytest.mark.parametrize('state, message', [('inactive', 'no está habilitada'), ('voided', 'anulada'),
                                            ('expired', 'venció'), ('depleted', 'no tiene saldo')])
def test_unusable_cards_rejected(ctx, state, message):
    admin, cashier, cat, _gift = ctx
    if state == 'inactive':
        card = _batch(admin).cards[0]
    else:
        card = _active_card(admin, cat, amount='900')
    if state == 'voided':
        cards.void(admin, card.id, 'Se perdió')
    if state == 'expired':
        card.expires_at = get_current_date_argentina() - timedelta(days=1)
        db.session.commit()
    if state == 'depleted':
        sale = open_sale(cashier, cat, quantity=1)
        payments.pay_with_gift_card(cashier, sale.id, _code(card), '900')
    sale = open_sale(cashier, cat, quantity=1)
    with pytest.raises(PosError, match=message):
        payments.pay_with_gift_card(cashier, sale.id, _code(card), '100')


@pytest.mark.parametrize('code', ['', 'GIFT-ZZZZZ-ZZZZZ', 'nada'])
def test_unknown_code_rejected(ctx, code):
    _admin, cashier, cat, _gift = ctx
    sale = open_sale(cashier, cat)
    with pytest.raises(PosError) as error:
        payments.pay_with_gift_card(cashier, sale.id, code, '100')
    assert error.value.status == 404 and error.value.message == 'Código de gift card inválido'


def test_voucher_code_is_not_a_gift_card(ctx):
    admin, cashier, cat, _gift = ctx
    card = _active_card(admin, cat)
    sale = open_sale(cashier, cat)
    with pytest.raises(PosError, match='inválido'):
        payments.pay_with_gift_card(cashier, sale.id, format_code(card.code), '100')  # GAL-…


def test_generic_payment_cannot_use_gift_card_method(ctx):
    _admin, cashier, cat, gift = ctx
    sale = open_sale(cashier, cat)
    with pytest.raises(PosError, match='código'):
        payment_service.add_payment(cashier, sale.id, gift.id, '100')


def test_inactive_gift_method_blocks_payment(ctx):
    admin, cashier, cat, gift = ctx
    card = _active_card(admin, cat)
    gift.is_active = False
    db.session.commit()
    sale = open_sale(cashier, cat)
    with pytest.raises(PosError, match='no está activo'):
        payments.pay_with_gift_card(cashier, sale.id, _code(card), '100')


def test_retry_with_same_request_id_does_not_charge_twice(ctx):
    admin, cashier, cat, _gift = ctx
    card = _active_card(admin, cat, amount='5000')
    sale = open_sale(cashier, cat)
    payments.pay_with_gift_card(cashier, sale.id, _code(card), '1000', client_request_id='abc')
    payments.pay_with_gift_card(cashier, sale.id, _code(card), '1000', client_request_id='abc')
    assert PosPayment.query.count() == 1 and ledger.balance(card.id) == Decimal('4000')


def test_cancelling_the_payment_returns_the_balance(ctx):
    admin, cashier, cat, _gift = ctx
    session = cash_service.open_session(admin, make_register().id, 0)
    card = _active_card(admin, cat, amount='5000')
    sale = open_sale(cashier, cat)
    payments.pay_with_gift_card(cashier, sale.id, _code(card), '2700')
    payment = PosPayment.query.one()
    sale = payment_service.cancel_payment(cashier, payment.id, 'Se equivocó de tarjeta')
    assert sale.status == 'billing' and ledger.balance(card.id) == Decimal('5000')
    assert payment.cancel_cash_session_id is None
    kinds = [m.kind for m in GiftCardMovement.query.order_by(GiftCardMovement.id)]
    assert kinds == ['load', 'redeem', 'redeem_reversal']
    summary = cash_service.session_summary(cash_service.load_session(session.id))
    assert all(m['method_name'] != 'Gift card' for m in summary['methods'])


def test_practice_sale_rejected(ctx):
    admin, cashier, cat, _gift = ctx
    card = _active_card(admin, cat)
    sale = open_sale(cashier, cat)
    sale.is_practice = True
    db.session.commit()
    with pytest.raises(PosError, match='práctica'):
        payments.pay_with_gift_card(cashier, sale.id, _code(card), '100')


def test_void_needs_reason(ctx):
    admin, _cashier, _cat, _gift = ctx
    card = _batch(admin).cards[0]
    with pytest.raises(PosError, match='motivo'):
        cards.void(admin, card.id, '  ')
    cards.void(admin, card.id, 'Se rompió al imprimir')
    assert _status(db.session.get(GiftCard, card.id)) == 'voided'


def test_totals_split_sold_into_redeemed_and_outstanding(ctx):
    admin, cashier, cat, _gift = ctx
    batch = _batch(admin, quantity=5)
    other = _batch(admin, quantity=2)
    ids = [c.id for c in batch.cards]
    for card_id, amount in zip(ids, ('4000', '3000', '2000', '1000')):
        cards.activate(admin, card_id, {'amount': amount, 'payment_method_id': cat.debito.id})
    cards.activate(admin, other.cards[0].id, {'amount': '500', 'payment_method_id': cat.debito.id})
    first, second, third, fourth = (db.session.get(GiftCard, i) for i in ids[:4])
    payments.pay_with_gift_card(cashier, open_sale(cashier, cat, quantity=2).id, _code(first), '1800')
    payments.pay_with_gift_card(cashier, open_sale(cashier, cat, quantity=1).id, _code(second), '900')
    third.expires_at = get_current_date_argentina() - timedelta(days=1)
    db.session.commit()
    cards.void(admin, fourth.id, 'Se perdió')

    summary = cards.batch_detail(batch.id)
    assert summary['sold'] == 4 and summary['inactive'] == 1
    assert summary['loaded_total'] == 10000 and summary['redeemed_total'] == 2700
    assert summary['outstanding'] == 4300  # 2200 + 2100
    assert summary['expired_balance'] == 2000 and summary['voided_balance'] == 1000

    total = cards.totals()
    assert total['issued'] == 7 and total['sold'] == 5
    assert total['loaded_total'] == 10500 and total['redeemed_total'] == 2700 and total['outstanding'] == 4800
    assert total['loaded_total'] == (total['redeemed_total'] + total['outstanding'] + total['expired_balance']
                                     + total['voided_balance'])


# API

def test_api_admin_creates_activates_and_cashier_pays(pos_app):
    client = pos_app.test_client()
    admin = make_user('admin@test.com', role='admin')
    cat = make_catalog()
    db.session.add(PaymentMethod(name='Gift card', kind='other', position=9, is_gift_card=True))
    db.session.commit()
    headers = auth_headers(client, admin)
    created = client.post(f'{BASE}/batches', json={'name': 'Navidad', 'quantity': 2}, headers=headers)
    assert created.status_code == 201
    card = created.get_json()['cards'][0]
    assert card['status'] == 'inactive'
    methods = client.get(f'{BASE}/sale-methods', headers=headers).get_json()['payment_methods']
    assert 'Gift card' not in [m['name'] for m in methods]
    activated = client.post(f"{BASE}/{card['id']}/activate", json={'amount': '4000', 'payment_method_id': cat.debito.id},
                            headers=headers)
    assert activated.status_code == 200 and activated.get_json()['balance'] == 4000

    cashier = make_user('caja@test.com', modules=('POS',))
    cashier_headers = auth_headers(client, cashier)
    looked = client.get(f'{BASE}/lookup', query_string={'code': card['code']}, headers=cashier_headers)
    assert looked.status_code == 200 and looked.get_json()['status'] == 'active'
    sale = open_sale(cashier, cat)
    paid = client.post(f'{BASE}/pos-sales/{sale.id}/pay', json={'code': card['code'], 'amount': 2700},
                       headers=cashier_headers)
    assert paid.status_code == 200 and paid.get_json()['status'] == 'closed'
    detail = client.get(f"{BASE}/{card['id']}", headers=headers).get_json()
    assert detail['balance'] == 1300 and [m['kind'] for m in detail['movements']] == ['load', 'redeem']
    summary = client.get(f'{BASE}/summary', headers=headers).get_json()
    assert summary['loaded_total'] == 4000 and summary['redeemed_total'] == 2700 and summary['outstanding'] == 1300
    # El cajero no gestiona tandas.
    assert client.get(f'{BASE}/batches', headers=cashier_headers).status_code == 403
    assert client.get(f'{BASE}/summary', headers=cashier_headers).status_code == 403
