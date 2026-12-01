from app.extensions import db
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import fake_mp, make_event, pos_app  # noqa: F401
from test_dinner_reservations import payload

BASE = '/api/public/dinner'


def test_event_info_hides_closed_without_options(fake_mp):
    make_event(with_options=False)
    data = pos_client().get(f'{BASE}/magnolia').get_json()
    assert data['reservations_open'] is False
    assert data['menu_price'] == 55000
    assert [s['label'] for s in data['availability']['slots']] == ['20:30', '21:00', '21:30', '22:00']


def pos_client():
    from flask import current_app
    return current_app.test_client()


def test_event_info_lists_active_options(fake_mp):
    event = make_event()
    event.options[0].is_active = False
    db.session.commit()
    data = pos_client().get(f'{BASE}/magnolia').get_json()
    assert data['reservations_open'] is True
    assert len(data['options']['entrada']) == 1
    assert len(data['options']['principal']) == 2


def test_create_and_status_flow(fake_mp):
    event = make_event()
    client = pos_client()
    response = client.post(f'{BASE}/magnolia/reservations', json=payload(event))
    assert response.status_code == 201
    body = response.get_json()
    code = body['code']
    assert body['init_point']
    status = client.get(f'{BASE}/reservations/{code}').get_json()
    assert status['status'] == 'pendiente'
    reservation_pref = next(iter(FakeMercadoPago.preferences))
    FakeMercadoPago.pay_preference(reservation_pref)
    status = client.get(f'{BASE}/reservations/{code}').get_json()
    assert status['status'] == 'confirmada'


def test_create_conflict_returns_availability(fake_mp):
    event = make_event(slot_capacity=1)
    response = pos_client().post(f'{BASE}/magnolia/reservations', json=payload(event))
    assert response.status_code == 409
    assert 'availability' in response.get_json()


def test_mp_notify_confirms(fake_mp):
    event = make_event()
    client = pos_client()
    code = client.post(f'{BASE}/magnolia/reservations', json=payload(event)).get_json()['code']
    payment = FakeMercadoPago.pay_preference(next(iter(FakeMercadoPago.preferences)))
    response = client.post(f'{BASE}/mp-notify?type=payment&data.id={payment["id"]}',
                           json={'type': 'payment', 'data': {'id': str(payment['id'])}})
    assert response.status_code == 200
    assert client.get(f'{BASE}/reservations/{code}').get_json()['status'] == 'confirmada'


def test_mp_notify_unknown_payment_returns_200(fake_mp):
    make_event()
    response = pos_client().post(f'{BASE}/mp-notify?type=payment&data.id=123456', json={})
    assert response.status_code == 200


def test_status_does_not_leak_contact(fake_mp):
    event = make_event()
    client = pos_client()
    code = client.post(f'{BASE}/magnolia/reservations', json=payload(event)).get_json()['code']
    data = client.get(f'{BASE}/reservations/{code}').get_json()
    assert 'email' not in data and 'phone' not in data
    assert data['first_name'] == 'Sofía'


def test_unknown_code_404(fake_mp):
    make_event()
    assert pos_client().get(f'{BASE}/reservations/MAG-ZZZZZZ').status_code == 404



def test_event_info_offers_kids_menu_only_when_priced(fake_mp):
    event = make_event(kids_menu_price='25000')
    data = pos_client().get(f'{BASE}/magnolia').get_json()
    assert data['kids_menu_price'] == 25000
    assert [o['name'] for o in data['options']['infantil']] == ['Milanesa con papas', 'Fideos con manteca']
    event.kids_menu_price = None
    db.session.commit()
    data = pos_client().get(f'{BASE}/magnolia').get_json()
    assert data['kids_menu_price'] is None
