"""Cambio de horario de una reserva desde la pantalla interna de la cena."""
from datetime import datetime, timedelta

import pytest
from flask import current_app

from app.extensions import db
from app.models.dinner import DinnerChangeLog
from app.services.dinner import reservations
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import auth_headers, fake_mp, make_event, make_user, pos_app, slot  # noqa: F401
from test_dinner_emails import _text, smtp  # noqa: F401
from test_dinner_reservations import payload

BASE = '/api/v1/dinner'


@pytest.fixture
def client(fake_mp):
    return current_app.test_client()


@pytest.fixture
def admin(client):
    return auth_headers(client, make_user('admin@test.com', role='admin'))


def confirmed(event, label='21:00', n=2):
    reservation = reservations.create('magnolia', payload(event, n=n, label=label))
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    return reservation


def move(client, admin, reservation, label, event, **body):
    return client.post(f'{BASE}/reservations/{reservation.id}/slot',
                       json={'slot_id': slot(event, label).id, **body}, headers=admin)


def test_move_confirmed_frees_old_slot_and_notifies(client, admin, smtp):
    event = make_event()
    reservation = confirmed(event)
    assert len(smtp.sent) == 1
    response = move(client, admin, reservation, '22:00', event)
    assert response.status_code == 200
    data = response.get_json()
    assert data['slot'] == '22:00'
    assert data['status'] == 'confirmada'
    by_slot = {s['label']: s for s in client.get(f'{BASE}/events/magnolia', headers=admin)
               .get_json()['summary']['by_slot']}
    assert by_slot['21:00']['confirmed'] == 0
    assert by_slot['22:00']['confirmed'] == 2
    assert len(smtp.sent) == 2
    assert smtp.sent[1]['Subject'].startswith('Cambiamos el horario de tu reserva')
    assert 'ahora es a las 22:00' in _text(smtp.sent[1])
    log = DinnerChangeLog.query.filter_by(action='reservation_slot_changed').one()
    assert log.detail['previous'] == '21:00'
    assert log.detail['slot'] == '22:00'


def test_move_without_notify_sends_no_mail(client, admin, smtp):
    event = make_event()
    reservation = confirmed(event)
    assert move(client, admin, reservation, '22:00', event, notify=False).status_code == 200
    assert len(smtp.sent) == 1


def test_move_respects_slot_capacity(client, admin):
    event = make_event(slot_capacity=3)
    confirmed(event, label='22:00')
    reservation = confirmed(event)
    response = move(client, admin, reservation, '22:00', event)
    assert response.status_code == 409
    assert 'quedan 1 lugares' in response.get_json()['error']
    db.session.refresh(reservation)
    assert reservation.slot.label == '21:00'


def test_move_respects_total_capacity_but_not_counting_itself(client, admin):
    event = make_event(capacity=4, slot_capacity=4)
    confirmed(event, label='20:30')
    reservation = confirmed(event)  # el total queda lleno: 4 de 4
    assert move(client, admin, reservation, '22:00', event).status_code == 200


def test_move_pending_with_hold(client, admin):
    event = make_event()
    pending = reservations.create('magnolia', payload(event))
    assert move(client, admin, pending, '20:30', event).get_json()['slot'] == '20:30'


def test_cannot_move_cancelled_or_expired(client, admin):
    event = make_event()
    expired = reservations.create('magnolia', payload(event))
    expired.hold_expires_at = datetime.utcnow() - timedelta(minutes=1)
    db.session.commit()
    assert move(client, admin, expired, '22:00', event).status_code == 409
    cancelled = confirmed(event, label='20:30')
    cancelled.status = 'cancelada'
    db.session.commit()
    assert move(client, admin, cancelled, '22:00', event).status_code == 409


def test_paid_without_room_moved_becomes_confirmed(client, admin, smtp):
    event = make_event()
    reservation = confirmed(event)
    reservation.status = 'pagada_sin_lugar'
    db.session.commit()
    response = move(client, admin, reservation, '22:00', event)
    assert response.get_json()['status'] == 'confirmada'
    assert smtp.sent[-1]['Subject'].startswith('Tu reserva para')


def test_rejects_same_or_foreign_slot(client, admin):
    event = make_event()
    other = make_event(slug='magnolia-2', series='otra')
    reservation = confirmed(event)
    assert move(client, admin, reservation, '21:00', event).status_code == 400
    foreign = client.post(f'{BASE}/reservations/{reservation.id}/slot', json={'slot_id': slot(other, '22:00').id},
                          headers=admin)
    assert foreign.status_code == 400
    assert client.post(f'{BASE}/reservations/{reservation.id}/slot', json={}, headers=admin).status_code == 400


def test_requires_eventos_permission(client):
    event = make_event()
    reservation = confirmed(event)
    employee = auth_headers(client, make_user('emp@test.com'))
    assert move(client, employee, reservation, '22:00', event).status_code == 403
