"""Invitación a Mis cafecitos para quienes reservaron la cena."""
from datetime import datetime

import pytest
from flask import current_app

from app.extensions import db
from app.models.dinner import DinnerChangeLog
from app.models.loyalty import Customer
from app.services.dinner import reservations
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import auth_headers, fake_mp, make_event, make_user, pos_app  # noqa: F401
from test_dinner_emails import _text, smtp  # noqa: F401
from test_dinner_reservations import payload

BASE = '/api/v1/dinner'


@pytest.fixture
def client(fake_mp):
    return current_app.test_client()


@pytest.fixture
def admin(client):
    return auth_headers(client, make_user('admin@test.com', role='admin'))


def confirmed(event, email='sofia@mail.com', **extra):
    reservation = reservations.create(event.series, payload(event, email=email, **extra))
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    return reservation


def invite_mails(smtp):
    return [m for m in smtp.sent if m['Subject'] == 'Sumate a Mis cafecitos de Galia']


def test_invites_confirmed_once_per_email_skipping_customers(client, admin, smtp):
    event = make_event()
    confirmed(event)
    confirmed(event, email='SOFIA@mail.com ', label='22:00')  # misma persona, dos reservas
    confirmed(event, email='ya@cliente.com', label='20:30')
    reservations.create('magnolia', payload(event, email='pendiente@mail.com'))  # sin pagar: no se invita
    db.session.add(Customer(email='Ya@Cliente.com', first_name='Ya', terms_accepted_at=datetime.utcnow(),
                            signup_method='email'))
    db.session.commit()
    preview = client.get(f'{BASE}/events/magnolia/loyalty-invites', headers=admin).get_json()
    assert preview == {'pending': 1, 'customers': 1, 'confirmed_emails': 2}
    result = client.post(f'{BASE}/events/magnolia/loyalty-invites', headers=admin).get_json()
    assert result['sent'] == 1 and result['failed'] == 0 and result['pending'] == 0
    mails = invite_mails(smtp)
    assert len(mails) == 1
    assert 'https://carta.test/cafecitos' in _text(mails[0])
    assert DinnerChangeLog.query.filter_by(action='loyalty_invites_sent').count() == 1
    # Un segundo envío no repite.
    assert client.post(f'{BASE}/events/magnolia/loyalty-invites', headers=admin).get_json()['sent'] == 0
    assert len(invite_mails(smtp)) == 1


def test_not_reinvited_in_another_edition(client, admin, smtp):
    first = make_event()
    confirmed(first)
    client.post(f'{BASE}/events/magnolia/loyalty-invites', headers=admin)
    second = make_event(slug='magnolia-2', series='otra')
    confirmed(second, email='Sofia@mail.com')
    assert client.get(f'{BASE}/events/magnolia-2/loyalty-invites', headers=admin).get_json()['pending'] == 0


def test_failed_mail_stays_pending(client, admin, smtp):
    event = make_event()
    confirmed(event)
    smtp.fail = True
    result = client.post(f'{BASE}/events/magnolia/loyalty-invites', headers=admin).get_json()
    assert result['sent'] == 0 and result['failed'] == 1 and result['pending'] == 1
    smtp.fail = False
    assert client.post(f'{BASE}/events/magnolia/loyalty-invites', headers=admin).get_json()['sent'] == 1


def test_requires_eventos_permission(client):
    make_event()
    employee = auth_headers(client, make_user('emp@test.com'))
    assert client.post(f'{BASE}/events/magnolia/loyalty-invites', headers=employee).status_code == 403
