import pytest

from app import create_app
from app.extensions import db
from app.models.user import User
from menu_fakes import FakeStorage


@pytest.fixture
def menu_app(monkeypatch):
    monkeypatch.setenv('MENU_PUBLIC_BASE_URL', 'https://cdn.test/menu')
    app = create_app('testing')
    app.extensions['menu_storage'] = FakeStorage()
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def menu_client(menu_app):
    return menu_app.test_client()


@pytest.fixture
def storage(menu_app):
    return menu_app.extensions['menu_storage']


def _login_headers(client, email, role):
    user = User(email=email, role=role, is_active=True)
    user.set_password('secret123')
    db.session.add(user)
    db.session.commit()
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'secret123'})
    return {'Authorization': f"Bearer {response.get_json()['token']}"}


@pytest.fixture
def admin_headers(menu_client):
    return _login_headers(menu_client, 'menu-admin@test.com', 'admin')


@pytest.fixture
def employee_headers(menu_client):
    return _login_headers(menu_client, 'menu-employee@test.com', 'employee')


@pytest.fixture(autouse=True)
def _dinner_today(monkeypatch):
    """La cena cierra cuando pasa su fecha: en los tests "hoy" es el 2/12/2026 para no depender del reloj."""
    from datetime import date
    from app.services.dinner import editions
    monkeypatch.setattr(editions, 'today', lambda: date(2026, 12, 2))
