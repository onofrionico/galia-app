"""Registro e ingreso a Mis cafecitos con código por mail, datos de perfil y reportes de cumpleaños y registros."""
from datetime import date, datetime, timedelta

import pytest

from app.extensions import db
from app.models.loyalty import Customer, CustomerLoginCode
from app.services import mailer
from app.services.loyalty import customer_auth
from app.services.loyalty.customer_auth import issue_customer_token
from loyalty_helpers import auth_headers, make_customer, make_user, pos_app  # noqa: F401

CODE_URL = '/api/public/loyalty/auth/email/code'
VERIFY_URL = '/api/public/loyalty/auth/email/verify'
PROFILE = {'accept_terms': True, 'first_name': 'Ana', 'last_name': 'Gómez', 'phone': '2323 44 5566',
           'birth_date': '1990-12-20', 'referral_source': 'instagram', 'promo_opt_in': True}


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, 'send_mail', lambda to, subject, html, text: sent.append(
        {'to': to, 'subject': subject, 'text': text, 'code': subject.rsplit(' ', 1)[-1]}))
    return sent


def _request_code(client, outbox, email='Ana@Test.com '):
    resp = client.post(CODE_URL, json={'email': email})
    assert resp.status_code == 200, resp.get_json()
    return outbox[-1]['code']


def test_code_is_mailed_and_only_its_hash_is_stored(pos_app, outbox):
    client = pos_app.test_client()
    code = _request_code(client, outbox)
    assert outbox[0]['to'] == 'ana@test.com' and len(code) == 6 and code in outbox[0]['text']
    row = CustomerLoginCode.query.one()
    assert row.email == 'ana@test.com' and code not in row.code_hash


def test_invalid_email_is_rejected(pos_app, outbox):
    client = pos_app.test_client()
    assert client.post(CODE_URL, json={'email': 'no-es-un-mail'}).status_code == 400
    assert outbox == []


def test_mail_failure_is_503_and_leaves_no_code(pos_app, monkeypatch):
    def boom(*_args):
        raise mailer.MailError('SMTP sin configurar')
    monkeypatch.setattr(mailer, 'send_mail', boom)
    resp = pos_app.test_client().post(CODE_URL, json={'email': 'ana@test.com'})
    assert resp.status_code == 503 and CustomerLoginCode.query.count() == 0


def test_too_many_codes_for_the_same_email(pos_app, outbox):
    client = pos_app.test_client()
    for _ in range(3):
        _request_code(client, outbox)
    assert client.post(CODE_URL, json={'email': 'ana@test.com'}).status_code == 429


def test_new_customer_registers_with_profile(pos_app, outbox):
    client = pos_app.test_client()
    code = _request_code(client, outbox)
    first = client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code})
    assert first.status_code == 409 and first.get_json() == {'needs_terms': True, 'needs_name': True}
    missing_name = client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code, 'accept_terms': True})
    assert missing_name.status_code == 400
    created = client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code, **PROFILE})
    body = created.get_json()
    assert created.status_code == 201 and body['token']
    assert body['customer']['signup_method'] == 'email' and body['customer']['profile_complete'] is True
    customer = Customer.query.one()
    assert customer.google_sub is None and customer.email == 'ana@test.com'
    assert customer.birth_date == date(1990, 12, 20) and customer.referral_source == 'instagram'
    assert customer.promo_opt_in_at is not None and customer.qr_token
    # El código ya se usó: no sirve para entrar de nuevo.
    assert client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code}).status_code == 401


def test_existing_customer_logs_in_with_code_even_if_registered_with_google(pos_app, outbox):
    client = pos_app.test_client()
    customer = make_customer(email='Ana@test.com', google_sub='g-1')
    code = _request_code(client, outbox, 'ana@test.com')
    resp = client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code})
    assert resp.status_code == 200
    me = client.get('/api/public/loyalty/me', headers={'Authorization': f"Bearer {resp.get_json()['token']}"})
    assert me.get_json()['qr_token'] == customer.qr_token


def test_wrong_code_counts_attempts_and_then_locks(pos_app, outbox):
    client = pos_app.test_client()
    code = _request_code(client, outbox)
    wrong = '000000' if code != '000000' else '111111'
    for _ in range(5):
        assert client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': wrong}).status_code == 401
    # Bloqueado aunque ahora venga el correcto.
    assert client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code, **PROFILE}).status_code == 401
    assert Customer.query.count() == 0


def test_expired_code(pos_app, outbox):
    client = pos_app.test_client()
    code = _request_code(client, outbox)
    row = CustomerLoginCode.query.one()
    row.expires_at = datetime.utcnow() - timedelta(minutes=1)
    db.session.commit()
    assert client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code, **PROFILE}).status_code == 401


@pytest.mark.parametrize('field,value', [('birth_date', '2999-01-01'), ('birth_date', 'ayer'),
                                         ('referral_source', 'tiktok-raro')])
def test_invalid_profile_data(pos_app, outbox, field, value):
    client = pos_app.test_client()
    code = _request_code(client, outbox)
    resp = client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code, **PROFILE, field: value})
    assert resp.status_code == 400 and Customer.query.count() == 0


def test_google_login_links_customer_registered_by_email(pos_app, outbox, monkeypatch):
    client = pos_app.test_client()
    code = _request_code(client, outbox)
    client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': code, **PROFILE})
    monkeypatch.setattr(customer_auth, 'verify_google_credential', lambda credential: {
        'sub': 'g-ana', 'email': 'ana@test.com', 'given_name': 'Ana', 'family_name': 'Gómez'})
    resp = client.post('/api/public/loyalty/auth/google', json={'credential': 'x'})
    assert resp.status_code == 200
    assert Customer.query.count() == 1 and Customer.query.one().google_sub == 'g-ana'


def test_google_signup_saves_birthday_and_source(pos_app, monkeypatch):
    monkeypatch.setattr(customer_auth, 'verify_google_credential', lambda credential: {
        'sub': 'g-2', 'email': 'lu@gmail.com', 'given_name': 'Lu', 'family_name': 'P'})
    resp = pos_app.test_client().post('/api/public/loyalty/auth/google', json={
        'credential': 'x', 'accept_terms': True, 'birth_date': '1985-03-02', 'referral_source': 'recomendacion',
        'first_name': 'Otro nombre'})
    customer = Customer.query.one()
    assert resp.status_code == 201 and customer.signup_method == 'google'
    assert customer.birth_date == date(1985, 3, 2) and customer.referral_source == 'recomendacion'
    assert customer.first_name == 'Lu'


def test_customer_completes_profile_later(pos_app):
    client = pos_app.test_client()
    customer = make_customer()
    headers = {'Authorization': f'Bearer {issue_customer_token(customer)}'}
    assert client.get('/api/public/loyalty/me', headers=headers).get_json()['profile_complete'] is False
    body = client.patch('/api/public/loyalty/me', headers=headers, json={
        'birth_date': '1992-07-15', 'referral_source': 'google', 'first_name': '', 'last_name': 'Paz'}).get_json()
    assert body['profile_complete'] is True and body['birth_date'] == '1992-07-15'
    assert body['first_name'] == 'Lucía' and body['last_name'] == 'Paz'


def test_birthdays_and_signups_reports(pos_app):
    client = pos_app.test_client()
    admin = make_user('admin@test.com', modules=('Fidelizacion',))
    headers = auth_headers(client, admin)
    a = make_customer(first='Ana', email='a@test.com')
    b = make_customer(first='Beto', email='b@test.com')
    c = make_customer(first='Caro', email='c@test.com')
    a.birth_date, b.birth_date, c.birth_date = date(1990, 12, 20), date(1980, 12, 3), date(1995, 5, 1)
    a.referral_source, a.signup_method = 'instagram', 'email'
    db.session.commit()
    rows = client.get('/api/v1/loyalty/admin/reports/birthdays?month=12', headers=headers).get_json()
    assert [(r['full_name'], r['day']) for r in rows] == [('Beto Pérez', 3), ('Ana Pérez', 20)]
    assert client.get('/api/v1/loyalty/admin/reports/birthdays?month=13', headers=headers).status_code == 400
    today = date.today()
    signups = client.get(f'/api/v1/loyalty/admin/reports/signups?from={today - timedelta(days=1)}&to={today + timedelta(days=1)}',
                         headers=headers).get_json()
    assert signups == {'total': 3, 'by_method': {'email': 1, 'google': 2},
                       'by_source': {'instagram': 1, 'sin_dato': 2}}
