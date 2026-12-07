from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models.dinner import DinnerReservation
from app.services.dinner import reservations
from app.services.dinner.errors import DinnerError
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import fake_mp, guests_payload, make_event, option_ids, pos_app, slot  # noqa: F401
from test_dinner_capacity import add


def payload(event, n=2, pairing=1, label='21:00', **extra):
    body = {'name': 'Sofía Romero', 'email': 'sofia@mail.com', 'phone': '11 5555 1234',
            'slot_id': slot(event, label).id, 'guests': guests_payload(event, n, pairing)}
    body.update(extra)
    return body


def paid(reservation, status='approved', amount=None):
    return FakeMercadoPago.pay_preference(reservation.mp_preference_id, status=status, amount=amount)


def test_create_pending_with_hold_and_preference(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    assert reservation.status == 'pendiente'
    assert reservation.total == Decimal('125000')
    assert reservation.deposit == Decimal('62500')
    assert reservation.code.startswith('MAG-') and len(reservation.code) == 10
    assert abs((reservation.hold_expires_at - datetime.utcnow()) - timedelta(minutes=15)) < timedelta(seconds=30)
    assert reservation.init_point
    assert [g.pairing for g in reservation.guests] == [True, False]


def test_create_rejects_when_slot_full(fake_mp):
    event = make_event()
    add(event, '21:00', 14)
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', payload(event))
    assert exc.value.status == 409
    assert 'availability' in exc.value.extra


def test_create_is_idempotent_by_client_request_id(fake_mp):
    event = make_event()
    first = reservations.create('magnolia', payload(event, client_request_id='req-1'))
    second = reservations.create('magnolia', payload(event, client_request_id='req-1'))
    assert first.id == second.id
    assert DinnerReservation.query.count() == 1


def test_create_normalizes_contact(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event, email=' Ana@Mail.COM ', phone='+54 9 11 5555-1234'))
    assert reservation.email == 'ana@mail.com'
    assert reservation.phone == '+5491155551234'
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', payload(event, phone='12345'))
    assert exc.value.status == 400


@pytest.mark.parametrize('field', ['name', 'email', 'phone'])
def test_create_requires_contact(fake_mp, field):
    event = make_event()
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', payload(event, **{field: '  '}))
    assert exc.value.status == 400


def test_create_rejects_inactive_or_wrong_course_option(fake_mp):
    event = make_event()
    body = payload(event, n=1)
    body['guests'][0]['starter_option_id'] = option_ids(event, 'principal')[0]
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', body)
    assert exc.value.status == 400
    event.options[0].is_active = False
    db.session.commit()
    body = payload(event, n=1)
    body['guests'][0]['starter_option_id'] = event.options[0].id
    with pytest.raises(DinnerError):
        reservations.create('magnolia', body)


def test_create_rejects_when_closed(fake_mp):
    event = make_event(reservations_open=False)
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', payload(event))
    assert exc.value.status == 409
    assert exc.value.message == 'Las reservas están cerradas'


def test_apply_payment_confirms(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    reservations.apply_payment(paid(reservation))
    assert reservation.status == 'confirmada'
    assert reservation.paid_amount == Decimal('62500')
    assert reservation.paid_at is not None


def test_apply_payment_twice_is_noop(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    payment = paid(reservation)
    reservations.apply_payment(payment)
    paid_at = reservation.paid_at
    reservations.apply_payment(payment)
    assert reservation.status == 'confirmada'
    assert reservation.paid_at == paid_at


def test_apply_payment_wrong_amount_keeps_pending(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    reservations.apply_payment(paid(reservation, amount=1000))
    assert reservation.status == 'pendiente'
    assert reservation.paid_amount == Decimal('1000')
    assert reservation.mp_payment_id is not None


def test_apply_payment_rejected_keeps_pending(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    reservations.apply_payment(paid(reservation, status='rejected'))
    assert reservation.status == 'pendiente'
    assert reservation.mp_payment_status == 'rejected'


def test_late_payment_confirms_if_room(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    reservation.hold_expires_at = datetime.utcnow() - timedelta(minutes=1)
    db.session.commit()
    reservations.apply_payment(paid(reservation))
    assert reservation.status == 'confirmada'


def test_late_payment_without_room_marks_pagada_sin_lugar(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    reservation.hold_expires_at = datetime.utcnow() - timedelta(minutes=1)
    db.session.commit()
    add(event, '21:00', 15)
    reservations.apply_payment(paid(reservation))
    assert reservation.status == 'pagada_sin_lugar'


def test_sync_from_mp_confirms_without_notification(fake_mp):
    event = make_event()
    reservation = reservations.create('magnolia', payload(event))
    paid(reservation)
    reservations.sync_from_mp(reservation)
    assert reservation.status == 'confirmada'


def test_preference_failure_releases_seats(fake_mp):
    event = make_event()
    FakeMercadoPago.fail_next('preference')
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', payload(event))
    assert exc.value.status == 502
    assert DinnerReservation.query.one().status == 'vencida'


def test_retry_after_preference_failure_creates_a_new_reservation(fake_mp):
    # El 502 avisa que no se generó el pago: el reintento con el mismo identificador tiene que poder pagar.
    event = make_event()
    FakeMercadoPago.fail_next('preference')
    with pytest.raises(DinnerError):
        reservations.create('magnolia', payload(event, client_request_id='req-7'))
    retry = reservations.create('magnolia', payload(event, client_request_id='req-7'))
    assert retry.status == 'pendiente'
    assert retry.init_point
    failed = DinnerReservation.query.filter(DinnerReservation.id != retry.id).one()
    assert failed.status == 'vencida'


def test_retry_with_same_request_id_after_expiry_is_rejected(fake_mp):
    event = make_event()
    first = reservations.create('magnolia', payload(event, client_request_id='req-9'))
    first.status = 'vencida'
    db.session.commit()
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', payload(event, client_request_id='req-9'))
    assert exc.value.status == 409


def kids_body(event, **kid_extra):
    from dinner_helpers import kid_payload
    body = payload(event, n=1, pairing=1)
    body['guests'].append(kid_payload(event, **kid_extra))
    return body


def test_child_guest_pays_kids_menu(fake_mp):
    event = make_event(kids_menu_price='25000')
    reservation = reservations.create('magnolia', kids_body(event))
    assert reservation.total == Decimal('95000')
    assert reservation.deposit == Decimal('47500')
    assert reservation.guests_count == 2
    kid = reservation.guests[1]
    assert kid.is_child is True
    assert kid.starter_option_id is None
    assert kid.main.course == 'infantil'
    assert reservation.guests[0].is_child is False


def test_child_never_has_pairing(fake_mp):
    event = make_event(kids_menu_price='25000')
    reservation = reservations.create('magnolia', kids_body(event, pairing=True, gluten_free=True))
    kid = reservation.guests[1]
    assert kid.pairing is False
    assert kid.gluten_free is True
    assert reservation.total == Decimal('95000')


def test_child_must_pick_a_kids_option(fake_mp):
    event = make_event(kids_menu_price='25000')
    body = kids_body(event)
    body['guests'][1]['main_option_id'] = option_ids(event, 'principal')[0]
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', body)
    assert exc.value.status == 400
    assert 'menú infantil' in exc.value.message


def test_child_rejected_when_kids_menu_not_offered(fake_mp):
    event = make_event(kids_menu_price='25000')
    event.kids_menu_price = None
    db.session.commit()
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', kids_body(event))
    assert exc.value.status == 400


def test_child_guest_dict_shows_kids_menu(fake_mp):
    event = make_event(kids_menu_price='25000')
    reservation = reservations.create('magnolia', kids_body(event))
    kid = reservations.guest_dict(reservation.guests[1])
    assert kid['is_child'] is True
    assert kid['starter'] == 'Menú infantil'
    assert kid['main'] == 'Milanesa con papas'


def _add_options(event, course, *names):
    from app.models.dinner import DinnerOption
    for n, name in enumerate(names, start=1):
        db.session.add(DinnerOption(event_id=event.id, course=course, name=name, position=n, is_active=True))
    db.session.commit()


def _gluten_free_guest(event, **extra):
    return {'starter_option_id': option_ids(event, 'sin_tacc_entrada')[0], 'main_option_id': option_ids(event, 'sin_tacc')[0],
            'dessert_option_id': option_ids(event, 'sin_tacc_postre')[0], 'pairing': False, 'gluten_free': True,
            'vegetarian': False, 'allergies': None, **extra}


def test_gluten_free_guest_picks_gluten_free_menu(fake_mp):
    event = make_event()
    _add_options(event, 'sin_tacc_entrada', 'Ensalada sin TACC')
    _add_options(event, 'sin_tacc', 'Risotto')
    _add_options(event, 'sin_tacc_postre', 'Flan')
    body = payload(event, n=1, pairing=0)
    body['guests'].append(_gluten_free_guest(event, pairing=True))
    reservation = reservations.create('magnolia', body)
    guest = reservation.guests[1]
    assert (guest.starter.name, guest.main.name, guest.dessert.name) == ('Ensalada sin TACC', 'Risotto', 'Flan')
    assert guest.pairing is True
    assert reservation.total == Decimal('125000')  # mismo precio que el menú común
    assert reservations.guest_dict(guest)['dessert'] == 'Flan'


def test_gluten_free_guest_cannot_pick_regular_dish_when_gluten_free_ones_exist(fake_mp):
    event = make_event()
    _add_options(event, 'sin_tacc_entrada', 'Ensalada sin TACC')
    _add_options(event, 'sin_tacc', 'Risotto')
    body = payload(event, n=1, pairing=0)
    body['guests'][0]['gluten_free'] = True
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', body)
    assert 'sin TACC' in exc.value.message


def test_gluten_free_guest_requires_dessert_when_loaded(fake_mp):
    event = make_event()
    _add_options(event, 'sin_tacc_entrada', 'Ensalada sin TACC')
    _add_options(event, 'sin_tacc', 'Risotto')
    _add_options(event, 'sin_tacc_postre', 'Flan')
    body = payload(event, n=1, pairing=0)
    body['guests'] = [_gluten_free_guest(event, dessert_option_id=None)]
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', body)
    assert 'postre' in exc.value.message


def test_gluten_free_without_gluten_free_options_uses_regular_menu(fake_mp):
    event = make_event()
    body = payload(event, n=1, pairing=0)
    body['guests'][0]['gluten_free'] = True
    reservation = reservations.create('magnolia', body)
    assert reservation.guests[0].gluten_free is True
    assert reservation.guests[0].dessert is None


def test_regular_guest_picks_dessert_when_loaded(fake_mp):
    event = make_event()
    _add_options(event, 'postre', 'Tiramisú', 'Flan')
    body = payload(event, n=1, pairing=0)
    body['guests'][0]['dessert_option_id'] = option_ids(event, 'postre')[1]
    reservation = reservations.create('magnolia', body)
    assert reservation.guests[0].dessert.name == 'Flan'
    assert reservations.guest_dict(reservation.guests[0])['dessert'] == 'Flan'


def test_regular_guest_requires_dessert_when_loaded(fake_mp):
    event = make_event()
    _add_options(event, 'postre', 'Tiramisú')
    with pytest.raises(DinnerError) as exc:
        reservations.create('magnolia', payload(event, n=1, pairing=0))
    assert 'postre' in exc.value.message


def test_regular_guest_cannot_pick_gluten_free_dessert(fake_mp):
    event = make_event()
    _add_options(event, 'postre', 'Tiramisú')
    _add_options(event, 'sin_tacc_postre', 'Flan')
    body = payload(event, n=1, pairing=0)
    body['guests'][0]['dessert_option_id'] = option_ids(event, 'sin_tacc_postre')[0]
    with pytest.raises(DinnerError):
        reservations.create('magnolia', body)
