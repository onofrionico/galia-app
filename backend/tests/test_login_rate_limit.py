"""Límite de intentos fallidos de login por IP (configurable)."""
import pytest

from app.extensions import db
from app.models.user import User
from app.utils import rate_limit as rl

URL = '/api/v1/auth/login'


@pytest.fixture
def limited(menu_app):
    menu_app.config.update(RATE_LIMIT_ENABLED=True, LOGIN_MAX_FAILED_ATTEMPTS=3,
                           LOGIN_FAILED_WINDOW_SECONDS=600)
    user = User(email='caja@test.com', role='employee', is_active=True)
    user.set_password('secret123')
    db.session.add(user)
    db.session.commit()
    rl.reset()
    yield menu_app
    rl.reset()


def _bad(client, **headers):
    return client.post(URL, json={'email': 'caja@test.com', 'password': 'mal'}, headers=headers)


def _good(client, **headers):
    return client.post(URL, json={'email': 'caja@test.com', 'password': 'secret123'}, headers=headers)


def test_blocks_after_configured_failed_attempts(limited, menu_client):
    assert [_bad(menu_client).status_code for _ in range(3)] == [401, 401, 401]
    blocked = _bad(menu_client)
    assert blocked.status_code == 429
    assert blocked.headers['Retry-After'].isdigit()
    assert 'intentos' in blocked.get_json()['error']
    # bloqueada también con la contraseña correcta, hasta que pase la ventana
    assert _good(menu_client).status_code == 429


def test_successful_logins_do_not_count(limited, menu_client):
    for _ in range(6):
        assert _good(menu_client).status_code == 200
    assert _bad(menu_client).status_code == 401


def test_other_ip_is_not_blocked(limited, menu_client):
    for _ in range(4):
        _bad(menu_client, **{'X-Forwarded-For': '1.1.1.1'})
    assert _bad(menu_client, **{'X-Forwarded-For': '1.1.1.1'}).status_code == 429
    assert _good(menu_client, **{'X-Forwarded-For': '2.2.2.2'}).status_code == 200


def test_missing_fields_do_not_count(limited, menu_client):
    for _ in range(5):
        assert menu_client.post(URL, json={}).status_code == 400
    assert _good(menu_client).status_code == 200


def test_window_expiry_unblocks(limited, menu_client, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(rl.time, 'monotonic', lambda: clock[0])
    for _ in range(3):
        _bad(menu_client)
    assert _good(menu_client).status_code == 429
    clock[0] += 601
    assert _good(menu_client).status_code == 200


def test_zero_disables_the_limit(limited, menu_client):
    limited.config['LOGIN_MAX_FAILED_ATTEMPTS'] = 0
    assert {_bad(menu_client).status_code for _ in range(6)} == {401}


def test_off_in_testing_by_default(menu_app, menu_client):
    rl.reset()
    user = User(email='x@test.com', role='employee', is_active=True)
    user.set_password('secret123')
    db.session.add(user)
    db.session.commit()
    statuses = {menu_client.post(URL, json={'email': 'x@test.com', 'password': 'no'}).status_code
                for _ in range(15)}
    assert statuses == {401}


def test_limits_come_from_env(monkeypatch):
    import importlib
    config_module = importlib.import_module('app.config')
    monkeypatch.setenv('LOGIN_MAX_FAILED_ATTEMPTS', '7')
    monkeypatch.setenv('LOGIN_FAILED_WINDOW_SECONDS', '120')
    reloaded = importlib.reload(config_module)
    try:
        assert reloaded.Config.LOGIN_MAX_FAILED_ATTEMPTS == 7
        assert reloaded.Config.LOGIN_FAILED_WINDOW_SECONDS == 120
    finally:
        monkeypatch.delenv('LOGIN_MAX_FAILED_ATTEMPTS')
        monkeypatch.delenv('LOGIN_FAILED_WINDOW_SECONDS')
        importlib.reload(config_module)
