import pytest
from flask import current_app

from app.extensions import db
from app.models import PosPayment
from app.services.dinner import pos_deposit, reservations
from app.services.dinner.errors import DinnerError
from app.services.mercadopago.fake import FakeMercadoPago
from app.services.pos import cash_service, payment_service, sale_service
from cash_helpers import make_register
from dinner_helpers import (auth_headers, fake_mp, make_catalog, make_event, make_user, pos_app,  # noqa: F401
                            slot, guests_payload)


@pytest.fixture
def setup(fake_mp):
    user = make_user('caja@test.com', modules=('POS',))
    catalog = make_catalog()
    methods = catalog
    session = cash_service.open_session(user, make_register().id, 0)
    event = make_event(menu_price='1000', pairing_price='0')
    body = {'name': 'Sofía Romero', 'email': 'sofia@mail.com', 'phone': '1155551234',
            'slot_id': slot(event, '21:00').id, 'guests': guests_payload(event, 2)}
    reservation = reservations.create('magnolia', body)
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    sale = sale_service.open_sale(user, 'counter')
    sale_service.add_item(user, sale.id, catalog.unidad.id, quantity=3)
    sale_service.confirm_batch(user, sale.id)
    return user, methods, session, event, reservation, sale


def test_search_finds_confirmed_not_applied(setup):
    *_, reservation, _sale = setup
    assert [r['code'] for r in pos_deposit.search('sofía')] == [reservation.code]
    assert [r['code'] for r in pos_deposit.search(reservation.code.lower())] == [reservation.code]
    assert [r['code'] for r in pos_deposit.search('1155551234')] == [reservation.code]


def test_apply_deposit_adds_payment_outside_cash_session(setup):
    user, _m, _s, _e, reservation, sale = setup
    sale = pos_deposit.apply(user, sale.id, reservation.id)
    payment = db.session.get(PosPayment, reservation.applied_payment_id)
    assert payment.cash_session_id is None
    assert payment.amount == reservation.deposit
    assert payment.mp_payment_id == reservation.mp_payment_id
    assert sale.balance == 2700 - 1000
    assert pos_deposit.search('sofía') == []


def test_deposit_not_expected_in_cash_summary(setup):
    user, methods, session, event, reservation, sale = setup
    pos_deposit.apply(user, sale.id, reservation.id)
    payment_service.add_payment(user, sale.id, methods.efectivo.id, 1700)
    summary = cash_service.session_summary(cash_service.load_session(session.id))
    names = [m['method_name'] for m in summary['methods']]
    assert 'Seña online (Mercado Pago)' not in names
    assert summary['collected_net'] == 1700


def test_deposit_applies_once(setup):
    user, _m, _s, _e, reservation, sale = setup
    pos_deposit.apply(user, sale.id, reservation.id)
    with pytest.raises(DinnerError) as exc:
        pos_deposit.apply(user, sale.id, reservation.id)
    assert exc.value.status == 409


def test_deposit_greater_than_balance_rejected(fake_mp):
    user = make_user('caja@test.com', modules=('POS',))
    catalog = make_catalog()
    event = make_event(menu_price='10000', pairing_price='0')
    body = {'name': 'Ana', 'email': 'a@mail.com', 'phone': '1155551234', 'slot_id': slot(event, '21:00').id,
            'guests': guests_payload(event, 1)}
    reservation = reservations.create('magnolia', body)
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    sale = sale_service.open_sale(user, 'counter')
    sale_service.add_item(user, sale.id, catalog.unidad.id, quantity=1)
    sale_service.confirm_batch(user, sale.id)
    with pytest.raises(DinnerError) as exc:
        pos_deposit.apply(user, sale.id, reservation.id)
    assert exc.value.message == 'La seña supera el saldo de la venta'


def test_pending_reservation_cannot_be_applied(setup):
    user, _m, _s, event, _r, sale = setup
    body = {'name': 'Leo', 'email': 'l@mail.com', 'phone': '1155550000', 'slot_id': slot(event, '22:00').id,
            'guests': guests_payload(event, 1)}
    pending = reservations.create('magnolia', body)
    with pytest.raises(DinnerError):
        pos_deposit.apply(user, sale.id, pending.id)


def test_cancel_deposit_payment_releases_reservation(setup):
    user, _m, session, _e, reservation, sale = setup
    pos_deposit.apply(user, sale.id, reservation.id)
    payment_id = reservation.applied_payment_id
    payment_service.cancel_payment(user, payment_id, 'Se aplicó por error')
    payment = db.session.get(PosPayment, payment_id)
    assert payment.cancel_cash_session_id is None
    db.session.refresh(reservation)
    assert reservation.applied_payment_id is None
    assert [r['code'] for r in pos_deposit.search('sofía')] == [reservation.code]


def test_api_routes(setup):
    user, _m, _s, _e, reservation, sale = setup
    client = current_app.test_client()
    headers = auth_headers(client, user)
    found = client.get('/api/v1/dinner/pos/reservations?q=sofía', headers=headers).get_json()
    assert found[0]['code'] == reservation.code
    response = client.post(f'/api/v1/dinner/pos/sales/{sale.id}/deposit', json={'reservation_id': reservation.id},
                           headers=headers)
    assert response.status_code == 200
    other = auth_headers(client, make_user('mozo@test.com'))
    assert client.get('/api/v1/dinner/pos/reservations?q=x', headers=other).status_code == 403


def test_deposit_not_taken_by_backdated_session_nor_listed_unassigned(fake_mp):
    from datetime import datetime, timedelta
    user = make_user('caja@test.com', modules=('POS',))
    catalog = make_catalog()
    event = make_event(menu_price='1000', pairing_price='0')
    body = {'name': 'Ana', 'email': 'a@mail.com', 'phone': '1155551234', 'slot_id': slot(event, '21:00').id,
            'guests': guests_payload(event, 2)}
    reservation = reservations.create('magnolia', body)
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    sale = sale_service.open_sale(user, 'counter')
    sale_service.add_item(user, sale.id, catalog.unidad.id, quantity=3)
    sale_service.confirm_batch(user, sale.id)
    pos_deposit.apply(user, sale.id, reservation.id)
    today = datetime.utcnow() - timedelta(hours=3)
    assert cash_service.unassigned_payments(today.date(), today.date()) == []
    opened = (datetime.utcnow() - timedelta(hours=1)).isoformat() + '+00:00'
    session = cash_service.open_session(user, make_register().id, 0, opened_at=opened)
    payment = db.session.get(PosPayment, reservation.applied_payment_id)
    assert payment.cash_session_id is None
    names = [m['method_name'] for m in cash_service.session_summary(cash_service.load_session(session.id))['methods']]
    assert 'Seña online (Mercado Pago)' not in names
