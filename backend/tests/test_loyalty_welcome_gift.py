"""Cafecito de regalo al registrarse en Mis cafecitos: un solo movimiento `welcome` por cliente nuevo."""
import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.loyalty import Customer, LoyaltyMovement, LoyaltySettings
from app.services import mailer
from app.services.loyalty import customer_auth, wallet
from loyalty_helpers import balance_of, make_customer, pos_app  # noqa: F401

GOOGLE = {'sub': 'g-new', 'email': 'nuevo@gmail.com', 'given_name': 'Nico', 'family_name': 'R'}
VERIFY_URL = '/api/public/loyalty/auth/email/verify'


@pytest.fixture
def fake_google(monkeypatch):
    monkeypatch.setattr(customer_auth, 'verify_google_credential', lambda credential: dict(GOOGLE))


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, 'send_mail', lambda to, subject, html, text: sent.append(subject.rsplit(' ', 1)[-1]))
    return sent


def _google_signup(client):
    return client.post('/api/public/loyalty/auth/google', json={'credential': 'x', 'accept_terms': True})


def _welcome(customer):
    return LoyaltyMovement.query.filter_by(customer_id=customer.id, kind='welcome').all()


def test_google_signup_gets_one_cafecito(pos_app, fake_google):
    client = pos_app.test_client()
    resp = _google_signup(client)
    assert resp.status_code == 201 and resp.get_json()['customer']['balance'] == 1
    customer = Customer.query.one()
    [gift] = _welcome(customer)
    assert gift.amount == 1 and gift.user_id is None and gift.reason is None
    movements = client.get('/api/public/loyalty/me/movements',
                           headers={'Authorization': f"Bearer {resp.get_json()['token']}"}).get_json()
    assert movements == [{'date': gift.created_at.date().isoformat(), 'kind': 'welcome', 'amount': 1,
                          'label': 'regalo de bienvenida'}]


def test_email_signup_gets_one_cafecito(pos_app, outbox):
    client = pos_app.test_client()
    client.post('/api/public/loyalty/auth/email/code', json={'email': 'ana@test.com'})
    resp = client.post(VERIFY_URL, json={'email': 'ana@test.com', 'code': outbox[-1], 'accept_terms': True,
                                         'first_name': 'Ana', 'last_name': 'Gómez'})
    assert resp.status_code == 201 and resp.get_json()['customer']['balance'] == 1
    assert len(_welcome(Customer.query.one())) == 1


def test_logging_in_again_does_not_give_another(pos_app, fake_google):
    client = pos_app.test_client()
    _google_signup(client)
    assert client.post('/api/public/loyalty/auth/google', json={'credential': 'x'}).status_code == 200
    assert _google_signup(client).status_code == 200
    customer = Customer.query.one()
    assert len(_welcome(customer)) == 1 and balance_of(customer) == 1


def test_existing_customers_get_nothing_retroactive(pos_app, fake_google):
    """Los que ya estaban registrados (y vinculan Google o vuelven a entrar) no reciben el regalo."""
    old = make_customer(email='nuevo@gmail.com', google_sub=None)
    old.google_sub = None
    db.session.commit()
    resp = pos_app.test_client().post('/api/public/loyalty/auth/google', json={'credential': 'x'})
    assert resp.status_code == 200 and resp.get_json()['customer']['balance'] == 0
    assert _welcome(old) == []


def test_zero_turns_the_gift_off(pos_app, fake_google):
    LoyaltySettings.get().welcome_cafecitos = 0
    db.session.commit()
    resp = _google_signup(pos_app.test_client())
    assert resp.status_code == 201 and resp.get_json()['customer']['balance'] == 0
    assert LoyaltyMovement.query.count() == 0


def test_amount_comes_from_settings(pos_app, fake_google):
    LoyaltySettings.get().welcome_cafecitos = 3
    db.session.commit()
    assert _google_signup(pos_app.test_client()).get_json()['customer']['balance'] == 3


def test_grant_welcome_is_once_per_customer(pos_app):
    customer = make_customer()
    assert wallet.grant_welcome(customer, 1) is not None
    assert wallet.grant_welcome(customer, 1) is None
    db.session.commit()
    assert len(_welcome(customer)) == 1


def test_database_rejects_a_second_welcome(pos_app):
    customer = make_customer()
    db.session.add(LoyaltyMovement(customer_id=customer.id, kind='welcome', amount=1))
    db.session.commit()
    db.session.add(LoyaltyMovement(customer_id=customer.id, kind='welcome', amount=1))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    # Otros tipos de movimiento no tienen ese tope.
    for _ in range(2):
        db.session.add(LoyaltyMovement(customer_id=customer.id, kind='adjustment', amount=1, reason='x'))
    db.session.commit()
