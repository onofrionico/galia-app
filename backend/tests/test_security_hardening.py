"""Endurecimiento contra abuso y sobrecarga (revisión de seguridad 2026-12).

IP real del rate limit, topes de la cena por IP, aviso de pago con id inválido, mail en segundo plano,
tamaño de los pedidos públicos y tope de per_page.
"""
import pytest

from app.extensions import db
from app.models.dinner import DinnerReservation
from app.services.dinner import emails
from app.services.mercadopago.fake import FakeMercadoPago
from app.utils import rate_limit as rl
from dinner_helpers import fake_mp, make_event, pos_app  # noqa: F401
from test_dinner_reservations import payload

BASE = '/api/public/dinner'
GOOGLE = '/api/public/loyalty/auth/google'


def _client():
    from flask import current_app
    return current_app.test_client()


@pytest.fixture
def limited(pos_app):
    pos_app.config.update(RATE_LIMIT_ENABLED=True, CLIENT_IP_HEADERS=None)
    rl.reset()
    yield pos_app
    rl.reset()


# --- IP real del cliente -------------------------------------------------------------------------------------

def test_spoofed_first_forwarded_for_does_not_bypass_the_limit(limited):
    """Rotar el primer valor de X-Forwarded-For (lo manda el cliente) ya no esquiva el límite."""
    client = _client()
    statuses = [client.post(GOOGLE, json={}, headers={'CF-Connecting-IP': '5.5.5.5',
                                                      'X-Forwarded-For': f'10.0.0.{i}, 172.68.0.1'}).status_code
                for i in range(12)]
    assert 429 not in statuses[:10]
    assert statuses[10:] == [429, 429]


def test_without_cloudflare_header_uses_last_forwarded_for(limited):
    client = _client()
    for i in range(10):
        client.post(GOOGLE, json={}, headers={'X-Forwarded-For': f'10.0.0.{i}, 7.7.7.7'})
    assert client.post(GOOGLE, json={}, headers={'X-Forwarded-For': '1.2.3.4, 7.7.7.7'}).status_code == 429
    assert client.post(GOOGLE, json={}, headers={'X-Forwarded-For': '8.8.8.8'}).status_code != 429


def test_cloudflare_header_identifies_different_clients(limited):
    client = _client()
    for _ in range(10):
        client.post(GOOGLE, json={}, headers={'CF-Connecting-IP': '5.5.5.5'})
    assert client.post(GOOGLE, json={}, headers={'CF-Connecting-IP': '5.5.5.5'}).status_code == 429
    assert client.post(GOOGLE, json={}, headers={'CF-Connecting-IP': '6.6.6.6'}).status_code != 429


def test_ip_headers_are_configurable(limited):
    limited.config['CLIENT_IP_HEADERS'] = 'X-Real-IP'
    with limited.test_request_context(headers={'CF-Connecting-IP': '5.5.5.5', 'X-Real-IP': '9.9.9.9'}):
        assert rl.client_ip() == '9.9.9.9'
    limited.config['CLIENT_IP_HEADERS'] = ''
    with limited.test_request_context(headers={'CF-Connecting-IP': '5.5.5.5'}, environ_base={'REMOTE_ADDR': '4.4.4.4'}):
        assert rl.client_ip() == '4.4.4.4'


def test_pruning_keeps_each_key_with_its_own_window(limited, monkeypatch):
    """Con muchas claves, limpiar con una ventana corta no borra los fallidos del login (ventana larga)."""
    clock = [1000.0]
    monkeypatch.setattr(rl.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(rl, '_MAX_KEYS', 3)
    with limited.test_request_context(headers={'CF-Connecting-IP': '1.1.1.1'}):
        rl.register_hit('login', 900)
    for ip in ('2.2.2.2', '3.3.3.3', '4.4.4.4'):
        with limited.test_request_context(headers={'CF-Connecting-IP': ip}):
            rl.register_hit('menu', 60)
    clock[0] += 120  # vencido para la ventana de 60 s, vigente para la de 900 s
    with limited.test_request_context(headers={'CF-Connecting-IP': '5.5.5.5'}):
        rl.register_hit('menu', 60)
    assert ('login', '1.1.1.1') in rl._hits
    assert ('menu', '2.2.2.2') not in rl._hits


# --- Cena: topes por IP ----------------------------------------------------------------------------------------

def test_pending_seats_are_capped_per_ip(fake_mp, limited):
    limited.config.update(DINNER_MAX_PENDING_SEATS_PER_IP=6, DINNER_RESERVATIONS_PER_IP_HOUR=0)
    event = make_event()
    client = _client()
    ip = {'CF-Connecting-IP': '5.5.5.5'}
    assert client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=4), headers=ip).status_code == 201
    blocked = client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=3, label='20:30'), headers=ip)
    assert blocked.status_code == 429
    assert 'esperando el pago' in blocked.get_json()['error']
    # entra justo en el tope, y otra conexión no queda afectada
    assert client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=2), headers=ip).status_code == 201
    other = client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=6), headers={'CF-Connecting-IP': '6.6.6.6'})
    assert other.status_code == 201
    stored = DinnerReservation.query.filter_by(client_ip='5.5.5.5').count()
    assert stored == 2


def test_paid_reservations_free_the_ip_cap(fake_mp, limited):
    limited.config.update(DINNER_MAX_PENDING_SEATS_PER_IP=4, DINNER_RESERVATIONS_PER_IP_HOUR=0)
    event = make_event()
    client = _client()
    ip = {'CF-Connecting-IP': '5.5.5.5'}
    code = client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=4), headers=ip).get_json()['code']
    payment = FakeMercadoPago.pay_preference(DinnerReservation.query.filter_by(code=code).one().mp_preference_id)
    client.post(f'{BASE}/mp-notify?type=payment&data.id={payment["id"]}', json={})
    assert DinnerReservation.query.filter_by(code=code).one().status == 'confirmada'
    assert client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=4), headers=ip).status_code == 201


def test_reservations_per_hour_count_only_created_ones(fake_mp, limited):
    limited.config.update(DINNER_MAX_PENDING_SEATS_PER_IP=0, DINNER_RESERVATIONS_PER_IP_HOUR=2)
    event = make_event()
    client = _client()
    ip = {'CF-Connecting-IP': '5.5.5.5'}
    invalid = payload(event, n=1)
    invalid['name'] = ''
    assert client.post(f'{BASE}/magnolia/reservations', json=invalid, headers=ip).status_code == 400
    statuses = [client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=1), headers=ip).status_code
                for _ in range(3)]
    assert statuses == [201, 201, 429]


def test_ip_caps_are_off_in_testing_by_default(fake_mp):
    event = make_event()
    client = _client()
    statuses = {client.post(f'{BASE}/magnolia/reservations', json=payload(event, n=10, label=label)).status_code
                for label in ('20:30', '21:00', '21:30')}
    assert statuses == {201}


# --- Aviso de pago -------------------------------------------------------------------------------------------

@pytest.mark.parametrize('payment_id', ['../users/me', '12a', '1' * 21, '١٢٣', ' ', '-5'])
def test_mp_notify_ignores_non_numeric_ids(fake_mp, monkeypatch, payment_id):
    calls = []
    monkeypatch.setattr(FakeMercadoPago, 'get_payment', lambda self, pid: calls.append(pid) or {})
    response = _client().post(f'{BASE}/mp-notify', json={'type': 'payment', 'data': {'id': payment_id}})
    assert response.status_code == 200
    assert calls == []


# --- Mail en segundo plano ---------------------------------------------------------------------------------

def test_confirmation_mail_runs_in_background_thread(fake_mp, pos_app, monkeypatch):
    pos_app.config['MAIL_IN_BACKGROUND'] = True
    sent = []
    monkeypatch.setattr(emails.mailer, 'send_mail', lambda to, subject, html, text: sent.append(to))
    event = make_event()
    client = _client()
    code = client.post(f'{BASE}/magnolia/reservations', json=payload(event)).get_json()['code']
    reservation = DinnerReservation.query.filter_by(code=code).one()
    threads = []
    original = emails.send_confirmation_in_background
    monkeypatch.setattr(emails, 'send_confirmation_in_background',
                        lambda r: threads.append(original(r)) or threads[-1])
    payment = FakeMercadoPago.pay_preference(reservation.mp_preference_id)
    assert client.post(f'{BASE}/mp-notify?type=payment&data.id={payment["id"]}', json={}).status_code == 200
    assert len(threads) == 1 and threads[0] is not None
    threads[0].join(timeout=10)
    assert sent == ['sofia@mail.com']
    db.session.expire_all()
    assert DinnerReservation.query.filter_by(code=code).one().email_sent_at is not None


# --- Tamaño de los pedidos y paginación -------------------------------------------------------------------

def test_public_endpoints_reject_large_bodies(fake_mp):
    make_event()
    big = {'name': 'x' * (70 * 1024)}
    response = _client().post(f'{BASE}/magnolia/reservations', json=big)
    assert response.status_code == 413
    assert response.get_json()['error']


def test_global_body_limit_returns_json_413(pos_app):
    pos_app.config['MAX_CONTENT_LENGTH'] = 1024
    response = _client().post('/api/v1/auth/login', data='x' * 4096, content_type='application/json')
    assert response.status_code == 413
    assert response.get_json() == {'error': 'El pedido es demasiado grande'}


@pytest.mark.parametrize('path', ['/api/v1/sales', '/api/v1/expenses'])
def test_per_page_is_capped(pos_app, path):
    from pos_helpers import auth_headers, make_user
    user = make_user('admin-paginas@test.com', role='admin')
    db.session.commit()
    client = _client()
    response = client.get(f'{path}?per_page=100000', headers=auth_headers(client, user))
    assert response.status_code == 200
    assert response.get_json()['per_page'] == 200
