from datetime import date

import pytest
from flask import current_app

from app.extensions import db
from app.models.dinner import DinnerChangeLog
from app.services.dinner import reservations
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import auth_headers, fake_mp, guests_payload, make_event, make_user, pos_app, slot  # noqa: F401
from test_dinner_reservations import payload

BASE = '/api/v1/dinner'


@pytest.fixture
def client(fake_mp):
    return current_app.test_client()


@pytest.fixture
def admin(client):
    return auth_headers(client, make_user('admin@test.com', role='admin'))


def confirmed(event, **guest_extra):
    body = payload(event)
    body['guests'] = guests_payload(event, 2, pairing=1)
    body['guests'][0].update(gluten_free=True)
    body['guests'][1].update(vegetarian=True, allergies='nueces')
    reservation = reservations.create('magnolia', body)
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    return reservation


def test_requires_eventos_permission(client, admin):
    make_event()
    employee = auth_headers(client, make_user('emp@test.com'))
    assert client.get(f'{BASE}/events/magnolia', headers=employee).status_code == 403
    allowed = auth_headers(client, make_user('ev@test.com', modules=('Eventos',)))
    assert client.get(f'{BASE}/events/magnolia', headers=allowed).status_code == 200
    assert client.get(f'{BASE}/events/magnolia', headers=admin).status_code == 200


def test_kitchen_counts_only_confirmed(client, admin):
    event = make_event()
    confirmed(event)
    reservations.create('magnolia', payload(event, label='22:00'))
    data = client.get(f'{BASE}/events/magnolia/kitchen', headers=admin).get_json()
    assert data['guests'] == 2
    assert data['gluten_free'] == 1
    assert data['vegetarian'] == 1
    assert data['pairings'] == 1
    assert [a['text'] for a in data['allergies']] == ['nueces']
    assert data['starters'] == [{'name': 'Entrada 1', 'count': 2}]


def test_summary_counts(client, admin):
    event = make_event()
    confirmed(event)
    reservations.create('magnolia', payload(event, label='22:00'))
    summary = client.get(f'{BASE}/events/magnolia', headers=admin).get_json()['summary']
    assert summary['confirmed_seats'] == 2
    assert summary['held_seats'] == 2
    assert summary['free_seats'] == 46
    assert summary['deposits_paid'] == 62500


def test_cannot_open_without_options(client, admin):
    make_event(with_options=False, reservations_open=False)
    response = client.put(f'{BASE}/events/magnolia', json={'reservations_open': True}, headers=admin)
    assert response.status_code == 409


def test_open_with_options(client, admin):
    make_event(reservations_open=False)
    response = client.put(f'{BASE}/events/magnolia', json={'reservations_open': True, 'address': 'Av. X 123'},
                          headers=admin)
    assert response.status_code == 200
    assert response.get_json()['is_open'] is True
    assert response.get_json()['address'] == 'Av. X 123'


def test_create_and_edit_option(client, admin):
    make_event(with_options=False, reservations_open=False)
    response = client.post(f'{BASE}/events/magnolia/options', json={'course': 'entrada', 'name': ' Burrata '},
                           headers=admin)
    assert response.status_code == 201
    option_id = response.get_json()['id']
    response = client.put(f'{BASE}/options/{option_id}', json={'description': 'Con tomates', 'is_active': False},
                          headers=admin)
    assert response.get_json() == {**response.get_json(), 'name': 'Burrata', 'description': 'Con tomates',
                                   'is_active': False}


def test_delete_used_option_conflicts(client, admin):
    event = make_event()
    confirmed(event)
    used = event.options[0].id
    assert client.delete(f'{BASE}/options/{used}', headers=admin).status_code == 409
    unused = event.options[1].id
    assert client.delete(f'{BASE}/options/{unused}', headers=admin).status_code == 200


def test_cancel_requires_reason_and_frees_seats(client, admin):
    event = make_event()
    reservation = confirmed(event)
    assert client.post(f'{BASE}/reservations/{reservation.id}/cancel', json={}, headers=admin).status_code == 400
    response = client.post(f'{BASE}/reservations/{reservation.id}/cancel', json={'reason': 'No pueden venir', 'refund_deposit': False},
                           headers=admin)
    assert response.status_code == 200
    assert response.get_json()['status'] == 'cancelada'
    summary = client.get(f'{BASE}/events/magnolia', headers=admin).get_json()['summary']
    assert summary['free_seats'] == 50


def test_list_filters_and_wrong_amount(client, admin):
    event = make_event()
    confirmed(event)
    pending = reservations.create('magnolia', payload(event, label='22:00'))
    reservations.apply_payment(FakeMercadoPago.pay_preference(pending.mp_preference_id, amount=10))
    rows = client.get(f'{BASE}/events/magnolia/reservations?status=pendiente', headers=admin).get_json()
    assert [r['code'] for r in rows] == [pending.code]
    assert rows[0]['wrong_amount'] is True
    by_slot = client.get(f'{BASE}/events/magnolia/reservations?slot_id={slot(event, "21:00").id}',
                         headers=admin).get_json()
    assert len(by_slot) == 1


def test_changes_are_logged(client, admin):
    make_event(reservations_open=False)
    client.put(f'{BASE}/events/magnolia', json={'address': 'Calle 1'}, headers=admin)
    client.post(f'{BASE}/events/magnolia/options', json={'course': 'principal', 'name': 'Risotto'}, headers=admin)
    assert [log.action for log in DinnerChangeLog.query.order_by(DinnerChangeLog.id)] == \
        ['event_updated', 'option_created']
    db.session.remove()


def test_wrong_amount_alert_survives_expiry(client, admin):
    from datetime import datetime, timedelta
    event = make_event()
    pending = reservations.create('magnolia', payload(event, label='22:00'))
    reservations.apply_payment(FakeMercadoPago.pay_preference(pending.mp_preference_id, amount=10))
    pending.hold_expires_at = datetime.utcnow() - timedelta(minutes=1)
    db.session.commit()
    rows = client.get(f'{BASE}/events/magnolia/reservations', headers=admin).get_json()
    assert rows[0]['status'] == 'vencida'
    assert rows[0]['wrong_amount'] is True


def test_kids_menu_price_and_option(client, admin):
    make_event(reservations_open=False)
    response = client.put(f'{BASE}/events/magnolia', json={'kids_menu_price': 25000}, headers=admin)
    assert response.status_code == 200
    assert response.get_json()['kids_menu_price'] == 25000
    assert DinnerChangeLog.query.filter_by(action='event_updated').count() == 1
    assert client.put(f'{BASE}/events/magnolia', json={'kids_menu_price': -1}, headers=admin).status_code == 400
    response = client.put(f'{BASE}/events/magnolia', json={'kids_menu_price': None}, headers=admin)
    assert response.get_json()['kids_menu_price'] is None
    response = client.post(f'{BASE}/events/magnolia/options', json={'course': 'infantil', 'name': 'Milanesa'},
                           headers=admin)
    assert response.status_code == 201
    assert response.get_json()['course'] == 'infantil'


def test_kitchen_counts_kids_menu(client, admin):
    from dinner_helpers import kid_payload
    event = make_event(kids_menu_price='25000')
    body = payload(event, n=1)
    body['guests'].append(kid_payload(event))
    reservation = reservations.create('magnolia', body)
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    data = client.get(f'{BASE}/events/magnolia/kitchen', headers=admin).get_json()
    assert data['guests'] == 2
    assert data['starters'] == [{'name': 'Entrada 1', 'count': 1}]
    assert data['mains'] == [{'name': 'Principal 1', 'count': 1}]
    assert data['kids'] == [{'name': 'Milanesa con papas', 'count': 1}]


def _cancel(client, admin, reservation, **body):
    return client.post(f'{BASE}/reservations/{reservation.id}/cancel', json={'reason': 'No pueden venir', **body},
                       headers=admin)


def test_cancel_paid_requires_refund_decision(client, admin):
    reservation = confirmed(make_event())
    response = _cancel(client, admin, reservation)
    assert response.status_code == 400
    assert 'seña' in response.get_json()['error']
    response = _cancel(client, admin, reservation, refund_deposit=True)
    assert response.status_code == 200
    assert response.get_json()['deposit_refunded'] is True
    log = DinnerChangeLog.query.filter_by(action='reservation_cancelled').one()
    assert log.detail['refund_deposit'] is True


def test_cancel_unpaid_needs_no_refund_decision(client, admin):
    event = make_event()
    pending = reservations.create('magnolia', payload(event, label='22:00'))
    response = _cancel(client, admin, pending)
    assert response.status_code == 200
    assert response.get_json()['deposit_refunded'] is None


def test_event_date_is_editable(client, admin):
    make_event(reservations_open=False)
    response = client.put(f'{BASE}/events/magnolia', json={'event_date': '2026-12-18'}, headers=admin)
    assert response.status_code == 200
    assert response.get_json()['event_date'] == '2026-12-18'
    log = DinnerChangeLog.query.filter_by(action='event_updated').one()
    assert log.detail == {'event_date': '2026-12-18'}
    for bad in ('', None, '18/12/2026', '2026-02-30'):
        response = client.put(f'{BASE}/events/magnolia', json={'event_date': bad}, headers=admin)
        assert response.status_code == 400, bad
    assert client.get('/api/public/dinner/magnolia').get_json()['event_date'] == '2026-12-18'
    make_event(slug='magnolia-2027-01-15', event_date=date(2027, 1, 15))
    response = client.put(f'{BASE}/events/magnolia', json={'event_date': '2027-01-15'}, headers=admin)
    assert response.status_code == 400
    assert response.get_json()['error'] == 'Ya hay una cena ese día'
