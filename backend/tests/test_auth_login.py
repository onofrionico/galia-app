"""Login tolerante (mayúsculas/espacios), cambio de contraseña propio y reseteo por el admin."""
from datetime import date

import pytest

from app import create_app
from app.extensions import db
from app.models.employee import Employee
from app.models.job_position import JobPosition
from app.models.user import User


@pytest.fixture
def app():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _user(email, password, role='employee'):
    user = User(email=email, role=role, is_active=True)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def _employee(user):
    position = JobPosition(name='Mozo', contract_type='full_time', hourly_rate=2500.0)
    db.session.add(position)
    db.session.commit()
    employee = Employee(user_id=user.id, first_name='Ana', last_name='Gómez', dni='30111222',
                        hire_date=date(2024, 1, 1), current_job_position_id=position.id, status='activo')
    db.session.add(employee)
    db.session.commit()
    return employee


def _login(client, email, password):
    return client.post('/api/v1/auth/login', json={'email': email, 'password': password})


def _headers(client, email, password):
    return {'Authorization': f"Bearer {_login(client, email, password).get_json()['token']}"}


@pytest.mark.parametrize('typed', ['ana@test.com', 'Ana@test.com', ' ANA@TEST.COM ', 'ana@test.com '])
def test_login_ignores_case_and_surrounding_spaces(client, typed):
    _user('ana@test.com', 'secret123')
    assert _login(client, typed, 'secret123').status_code == 200


def test_login_matches_legacy_email_stored_with_uppercase(client):
    _user('Legacy@Test.com', 'secret123')
    assert _login(client, 'legacy@test.com', 'secret123').status_code == 200


def test_login_wrong_password_still_fails(client):
    _user('ana@test.com', 'secret123')
    assert _login(client, 'ana@test.com', 'otra-cosa').status_code == 401


def test_change_password(client):
    _user('ana@test.com', 'secret123')
    headers = _headers(client, 'ana@test.com', 'secret123')

    bad = client.post('/api/v1/auth/change-password', headers=headers,
                      json={'current_password': 'mal', 'new_password': 'nueva123'})
    assert bad.status_code == 400
    short = client.post('/api/v1/auth/change-password', headers=headers,
                        json={'current_password': 'secret123', 'new_password': '123'})
    assert short.status_code == 400

    ok = client.post('/api/v1/auth/change-password', headers=headers,
                     json={'current_password': 'secret123', 'new_password': 'nueva123'})
    assert ok.status_code == 200
    assert _login(client, 'ana@test.com', 'secret123').status_code == 401
    assert _login(client, 'ana@test.com', 'nueva123').status_code == 200


def test_admin_resets_employee_password(client):
    _user('admin@test.com', 'admin123', role='admin')
    employee = _employee(_user('ana@test.com', 'olvidada'))
    headers = _headers(client, 'admin@test.com', 'admin123')

    short = client.post(f'/api/v1/employees/{employee.id}/reset-password', headers=headers,
                        json={'new_password': '12'})
    assert short.status_code == 400

    ok = client.post(f'/api/v1/employees/{employee.id}/reset-password', headers=headers,
                     json={'new_password': 'temporal1'})
    assert ok.status_code == 200
    assert ok.get_json()['email'] == 'ana@test.com'
    assert _login(client, 'ana@test.com', 'temporal1').status_code == 200


def test_employee_cannot_reset_other_passwords(client):
    victim = _employee(_user('ana@test.com', 'secret123'))
    _user('otro@test.com', 'otro1234')
    headers = _headers(client, 'otro@test.com', 'otro1234')

    resp = client.post(f'/api/v1/employees/{victim.id}/reset-password', headers=headers,
                       json={'new_password': 'hackeada'})
    assert resp.status_code == 403
    assert _login(client, 'ana@test.com', 'secret123').status_code == 200


def test_employee_email_is_saved_normalized(client):
    _user('admin@test.com', 'admin123', role='admin')
    employee = _employee(_user('ana@test.com', 'secret123'))
    headers = _headers(client, 'admin@test.com', 'admin123')

    resp = client.put(f'/api/v1/employees/{employee.id}', headers=headers, json={'email': '  Ana.Nueva@Test.com '})
    assert resp.status_code == 200
    assert db.session.get(User, employee.user_id).email == 'ana.nueva@test.com'
