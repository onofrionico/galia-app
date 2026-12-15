"""Reservas cargadas a mano desde Galia (WhatsApp, teléfono, en persona)."""
from datetime import date, datetime, timedelta

import pytest
from flask import current_app

from app.models.dinner import DinnerChangeLog, DinnerReservation
from app.services.dinner import capacity, invites, manual, pos_deposit, reservations
from app.services.dinner.errors import DinnerError
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import auth_headers, fake_mp, guests_payload, make_event, make_user, pos_app, slot  # noqa: F401
from test_dinner_emails import smtp  # noqa: F401

BASE = '/api/v1/dinner'


def body(event, n=2, pairing=1, label='21:00', **extra):
    data = {'name': 'Laura Gómez', 'phone': '11 4444 5555', 'slot_id': slot(event, label).id,
            'guests': guests_payload(event, n, pairing), 'deposit_mode': 'none'}
    data.update(extra)
    return data


@pytest.fixture
def client(fake_mp):
    return current_app.test_client()


@pytest.fixture
def admin(client):
    return auth_headers(client, make_user('admin@test.com', role='admin'))


@pytest.fixture
def user(pos_app):
    return make_user('carga@test.com', role='admin')


def test_without_deposit_is_confirmed_and_takes_seats(fake_mp, user):
    event = make_event()
    reservation = manual.create(user, event, body(event, notes='Vino por WhatsApp'))
    assert reservation.status == 'confirmada'
    assert reservation.source == 'manual' and reservation.created_by == user.id
    assert reservation.email is None and reservation.notes == 'Vino por WhatsApp'
    assert float(reservation.total) == 125000 and float(reservation.deposit) == 0
    assert float(reservations.balance(reservation)) == 125000
    assert reservation.mp_preference_id is None
    assert capacity.slot_free(event, slot(event, '21:00').id) == 13
    log = DinnerChangeLog.query.filter_by(action='reservation_created_manually').one()
    assert log.detail['code'] == reservation.code and log.detail['deposit_mode'] == 'none'


def test_only_name_is_required(fake_mp, user):
    event = make_event()
    reservation = manual.create(user, event, body(event, phone='', email=None))
    assert reservation.status == 'confirmada'
    assert reservation.phone is None and reservation.email is None


def test_does_not_need_public_reservations_open(fake_mp, user):
    event = make_event(reservations_open=False)
    assert manual.create(user, event, body(event)).status == 'confirmada'


def test_rejects_past_dinner(fake_mp, user):
    event = make_event(event_date=date(2026, 11, 20))
    with pytest.raises(DinnerError) as exc:
        manual.create(user, event, body(event))
    assert exc.value.status == 409


def test_rejects_without_menu(fake_mp, user):
    event = make_event(with_options=False)
    data = {'name': 'Laura', 'phone': '11 4444 5555', 'slot_id': slot(event, '21:00').id, 'deposit_mode': 'none',
            'guests': [{}]}
    with pytest.raises(DinnerError) as exc:
        manual.create(user, event, data)
    assert exc.value.status == 409


def test_respects_slot_capacity(fake_mp, user):
    event = make_event(slot_capacity=3)
    manual.create(user, event, body(event, n=2))
    with pytest.raises(DinnerError) as exc:
        manual.create(user, event, body(event, n=2))
    assert exc.value.status == 409
    assert 'quedan 1 lugares' in exc.value.message


@pytest.mark.parametrize('extra, message', [
    ({'name': ' '}, 'nombre'), ({'phone': '12'}, 'teléfono'), ({'email': 'mal'}, 'mail'),
    ({'deposit_mode': 'efectivo'}, 'seña'), ({'deposit_mode': 'link', 'hold_hours': 100}, 'apartado'),
    ({'slot_id': 999}, 'horario'),
])
def test_validation(fake_mp, user, extra, message):
    event = make_event()
    with pytest.raises(DinnerError) as exc:
        manual.create(user, event, body(event, **extra))
    assert message in exc.value.message


def test_link_keeps_pending_with_payment_link_and_confirms_on_payment(fake_mp, user, smtp):
    event = make_event()
    before = datetime.utcnow()
    reservation = manual.create(user, event, body(event, deposit_mode='link', hold_hours=6,
                                                  email='Laura@Mail.com'))
    assert reservation.status == 'pendiente' and reservation.init_point
    assert float(reservation.deposit) == 62500
    assert reservation.email == 'laura@mail.com'
    assert reservation.hold_expires_at >= before + timedelta(hours=6) - timedelta(seconds=5)
    preference = FakeMercadoPago.preferences[reservation.mp_preference_id]['body']
    assert preference['external_reference'] == reservation.code
    assert preference['payer']['email'] == 'laura@mail.com'
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    assert reservation.status == 'confirmada'
    assert len(smtp.sent) == 1


def test_link_without_email_has_no_payer_email(fake_mp, user, smtp):
    event = make_event()
    reservation = manual.create(user, event, body(event, deposit_mode='link'))
    assert 'email' not in FakeMercadoPago.preferences[reservation.mp_preference_id]['body']['payer']
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    assert reservation.status == 'confirmada'
    assert smtp.sent == [] and reservation.email_error is None


def test_link_failure_frees_seats(fake_mp, user):
    event = make_event()
    FakeMercadoPago.fail_next('preference')
    with pytest.raises(DinnerError) as exc:
        manual.create(user, event, body(event, deposit_mode='link'))
    assert exc.value.status == 502
    assert DinnerReservation.query.one().status == 'vencida'
    assert capacity.slot_free(event, slot(event, '21:00').id) == 15


def test_confirmation_mail_without_deposit(fake_mp, user, smtp):
    event = make_event()
    reservation = manual.create(user, event, body(event, email='laura@mail.com'))
    assert reservation.email_sent_at is not None
    text = smtp.sent[0].get_body(preferencelist=('plain',)).get_content()
    assert 'Seña pagada' not in text
    assert 'A pagar en la cena: $125000' in text


def test_without_deposit_is_not_offered_in_pos(fake_mp, user):
    event = make_event()
    manual.create(user, event, body(event))
    assert pos_deposit.search('Laura') == []


def test_without_email_is_skipped_by_loyalty_invites(fake_mp, user):
    event = make_event()
    manual.create(user, event, body(event))
    assert invites.pending(event) == {}
    assert invites.summary(event)['confirmed_emails'] == 0


def test_api_create_and_list(client, admin):
    event = make_event()
    response = client.post(f'{BASE}/events/magnolia/reservations', headers=admin,
                           json=body(event, notes='WhatsApp'))
    assert response.status_code == 201, response.get_json()
    created = response.get_json()
    assert created['source'] == 'manual' and created['created_by'] == 'admin@test.com'
    assert created['notes'] == 'WhatsApp' and created['status'] == 'confirmada'
    listed = client.get(f'{BASE}/events/magnolia/reservations', headers=admin).get_json()
    assert [r['code'] for r in listed] == [created['code']]
    resend = client.post(f"{BASE}/reservations/{created['id']}/resend-email", headers=admin)
    assert resend.status_code == 409


def test_api_link_returns_init_point(client, admin):
    event = make_event()
    created = client.post(f'{BASE}/events/magnolia/reservations', headers=admin,
                          json=body(event, deposit_mode='link')).get_json()
    assert created['status'] == 'pendiente' and created['init_point']


def test_api_requires_eventos_permission(client):
    event = make_event()
    employee = auth_headers(client, make_user('emp@test.com'))
    response = client.post(f'{BASE}/events/magnolia/reservations', headers=employee, json=body(event))
    assert response.status_code == 403
