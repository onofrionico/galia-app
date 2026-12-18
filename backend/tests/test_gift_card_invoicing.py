"""Gift cards: se facturan al venderlas, y el consumo con la tarjeta no se vuelve a facturar."""
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Invoice
from app.models.gift_cards import GiftCard
from app.models.pos import PaymentMethod
from app.services.fiscal import arca, guard, invoice_service
from app.services.fiscal.arca.fake import FakeArca
from app.services.gift_cards import cards, invoicing, ledger, payments
from app.services.pos import cash_service
from app.services.pos.errors import PosError
from app.services.vouchers.codes import format_code
from cash_helpers import make_register
from fiscal_helpers import configure_fiscal
from voucher_helpers import auth_headers, make_catalog, make_user, open_sale, pos_app  # noqa: F401

BASE = '/api/v1/gift-cards'


@pytest.fixture
def ctx(pos_app, monkeypatch):
    FakeArca.reset()
    monkeypatch.setattr(arca, 'get_gateway', lambda settings: FakeArca())
    admin = make_user('admin@test.com', role='admin')
    cashier = make_user('caja@test.com', modules=('POS', 'Anular', 'Cobrar'))
    cat = make_catalog()
    gift = PaymentMethod(name='Gift card', kind='other', position=9, is_gift_card=True)
    db.session.add(gift)
    db.session.commit()
    configure_fiscal()
    return admin, cashier, cat, gift


def _sold_card(admin, cat, method, amount='6000'):
    batch = cards.create_batch(admin, {'name': 'Navidad', 'quantity': 2})
    card = batch.cards[0]
    cards.activate(admin, card.id, {'amount': amount, 'payment_method_id': method.id})
    return db.session.get(GiftCard, card.id)


def _cash_card(admin, cat, amount='6000'):
    cash_service.open_session(admin, make_register().id, 0)
    return _sold_card(admin, cat, cat.efectivo, amount)


def _state(card):
    return invoicing.invoice_states([card])[card.id]['state']


def test_card_sold_in_cash_is_invoiced_when_sold(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _cash_card(admin, cat)
    assert _state(card) == 'to_invoice'
    preview = invoicing.preview(card.id)
    assert preview['amount'] == '6000.00' and len(preview['groups']) == 1
    assert preview['lines'][0]['description'] == f'Gift card {format_code(card.code, ledger.PREFIX)}'
    invoice = invoicing.issue(admin, card.id, None)
    assert invoice.status == 'authorized' and invoice.total == Decimal('6000')
    assert invoice.gift_card_id == card.id and invoice.sale_id is None and invoice.payments == []
    assert invoice.lines[0]['description'].startswith('Gift card GIFT-')
    assert _state(card) == 'invoiced'
    assert cards.card_detail(card.id)['invoice_label'] == invoice.label
    assert invoicing.preview(card.id)['groups'] == []


def test_card_invoiced_only_once(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _cash_card(admin, cat)
    invoicing.issue(admin, card.id, None)
    with pytest.raises(PosError, match='ya tiene la Factura'):
        invoicing.issue(admin, card.id, None)
    assert Invoice.query.filter_by(gift_card_id=card.id).count() == 1


def test_credit_note_lets_it_be_invoiced_again(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _cash_card(admin, cat)
    invoice = invoicing.issue(admin, card.id, None)
    credit = invoice_service.cancel(_cashier, invoice.id)
    assert credit.status == 'authorized' and credit.sale_id is None
    assert _state(card) == 'to_invoice'


def test_card_sold_with_externally_invoiced_method_needs_no_invoice(ctx):
    admin, _cashier, cat, _gift = ctx
    card = _sold_card(admin, cat, cat.debito)  # el débito lo factura otro sistema
    assert _state(card) == 'external' and invoicing.preview(card.id)['groups'] == []
    with pytest.raises(PosError, match='factura otro sistema'):
        invoicing.issue(admin, card.id, None)


def test_unsold_or_voided_card_is_not_invoiced(ctx):
    admin, _cashier, cat, _gift = ctx
    batch = cards.create_batch(admin, {'name': 'Navidad', 'quantity': 1})
    assert _state(batch.cards[0]) == 'none'
    with pytest.raises(PosError, match='todavía no se vendió'):
        invoicing.issue(admin, batch.cards[0].id, None)
    card = _cash_card(admin, cat)
    cards.void(admin, card.id, 'Se perdió')
    with pytest.raises(PosError, match='anulada'):
        invoicing.issue(admin, card.id, None)


def test_spending_the_card_is_never_invoiced_again(ctx):
    admin, cashier, cat, gift = ctx
    gift.invoiced_externally = False  # aunque alguien lo marque a mano, el consumo no se factura
    db.session.commit()
    card = _cash_card(admin, cat)
    sale = open_sale(cashier, cat)  # 2700
    sale = payments.pay_with_gift_card(cashier, sale.id, format_code(card.code, ledger.PREFIX), '2700')
    assert sale.status == 'closed'
    assert invoice_service.preview(sale.id)['groups'] == []
    assert guard.has_uninvoiced_payments(sale) is False
    with pytest.raises(PosError, match='lo factura otro sistema'):
        invoice_service.issue(cashier, sale.id, None)


def test_mixed_sale_invoices_only_the_other_method(ctx):
    admin, cashier, cat, _gift = ctx
    card = _cash_card(admin, cat, amount='1000')
    sale = open_sale(cashier, cat)  # 2700
    payments.pay_with_gift_card(cashier, sale.id, format_code(card.code, ledger.PREFIX), '1000')
    from app.services.pos import payment_service
    payment_service.add_payment(cashier, sale.id, cat.efectivo.id, 1700)
    preview = invoice_service.preview(sale.id)
    assert preview['amount'] == '1700.00'
    invoice = invoice_service.issue(cashier, sale.id, None)
    assert invoice.total == Decimal('1700')


def test_gift_card_method_cannot_be_marked_as_invoiced(ctx):
    admin, _cashier, _cat, gift = ctx
    from flask import current_app
    client = current_app.test_client()
    response = client.put(f'/api/v1/pos/config/payment-methods/{gift.id}', json={'invoiced_externally': False},
                          headers=auth_headers(client, admin))
    assert response.status_code == 400 and 'se factura cuando se vende' in response.get_json()['error']


def test_api_invoice_flow(ctx):
    admin, cashier, cat, _gift = ctx
    from flask import current_app
    client = current_app.test_client()
    card = _cash_card(admin, cat)
    headers = auth_headers(client, admin)
    preview = client.get(f'{BASE}/{card.id}/invoice-preview', headers=headers)
    assert preview.status_code == 200 and preview.get_json()['invoice_state'] == 'to_invoice'
    issued = client.post(f'{BASE}/{card.id}/invoice', json={'customer': None, 'print': False}, headers=headers)
    assert issued.status_code == 201 and issued.get_json()['gift_card_id'] == card.id
    assert client.get(f'{BASE}/{card.id}', headers=headers).get_json()['invoice_state'] == 'invoiced'
    denied = client.post(f'{BASE}/{card.id}/invoice', json={}, headers=auth_headers(client, cashier))
    assert denied.status_code == 403
