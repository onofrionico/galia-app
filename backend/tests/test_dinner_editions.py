from datetime import date, datetime
from decimal import Decimal

import pytest

from app.extensions import db
from app.models.dinner import DinnerChangeLog, DinnerEvent, DinnerOption
from app.services.dinner import editions, reservations
from app.services.dinner.errors import DinnerError
from dinner_helpers import fake_mp, make_event, make_user, pos_app  # noqa: F401
from test_dinner_reservations import payload


def _today(monkeypatch, value):
    monkeypatch.setattr(editions, 'today', lambda: value)


def _second(**kw):
    return make_event(slug='magnolia-2027-01-15', event_date=date(2027, 1, 15), **kw)


def test_current_edition_picks_next_upcoming(pos_app, monkeypatch):
    make_event()
    _second()
    _today(monkeypatch, date(2026, 12, 2))
    assert editions.current_edition('magnolia').slug == 'magnolia'
    _today(monkeypatch, date(2026, 12, 12))
    assert editions.current_edition('magnolia').slug == 'magnolia-2027-01-15'
    _today(monkeypatch, date(2027, 2, 1))
    assert editions.current_edition('magnolia').slug == 'magnolia-2027-01-15'
    with pytest.raises(DinnerError):
        editions.current_edition('otra')


def test_is_open_false_after_event_date(pos_app, monkeypatch):
    event = make_event()
    assert reservations.is_open(event)
    _today(monkeypatch, date(2026, 12, 11))
    assert reservations.is_open(event)
    _today(monkeypatch, date(2026, 12, 12))
    assert not reservations.is_open(event)


def test_create_edition_copies_last(pos_app):
    user = make_user('admin@galia.test', role='admin')
    last = make_event(kids_menu_price='25000')
    last.reservations_close_at = datetime(2026, 12, 10, 23, 0)
    last.description, last.drink_description, last.address = 'Presentación', 'Una copa', 'Galia, Luján'
    inactive = DinnerOption(event_id=last.id, course='entrada', name='Vieja', position=3, is_active=False)
    db.session.add(inactive)
    db.session.commit()
    new = editions.create_edition(user, 'magnolia', {'event_date': '2027-01-15'})
    assert new.slug == 'magnolia-2027-01-15' and new.series == 'magnolia'
    assert new.event_date == date(2027, 1, 15)
    assert new.reservations_open is False and new.reservations_close_at is None
    for field in ('name', 'description', 'drink_description', 'address', 'includes', 'menu_price', 'pairing_price',
                  'kids_menu_price', 'deposit_percent', 'total_capacity', 'hold_minutes',
                  'deposit_payment_method_id'):
        assert getattr(new, field) == getattr(last, field), field
    assert [(s.label, s.capacity, s.position) for s in new.slots] == \
        [(s.label, s.capacity, s.position) for s in last.slots]
    copied = sorted((o.course, o.name, o.position, o.is_active) for o in new.options)
    original = sorted((o.course, o.name, o.position, True) for o in last.options if o.is_active)
    assert copied == original
    log = DinnerChangeLog.query.filter_by(event_id=new.id, action='edition_created').one()
    assert log.detail == {'from': 'magnolia', 'event_date': '2027-01-15'}


def test_create_edition_rejects_past_and_duplicate(pos_app):
    user = make_user('admin@galia.test', role='admin')
    make_event()
    for value, message in (('2026-12-01', 'La fecha no puede ser pasada'),
                           ('2026-12-11', 'Ya hay una cena ese día'),
                           ('15/01/2027', 'La fecha de la cena es inválida'),
                           (None, 'La fecha de la cena es inválida')):
        with pytest.raises(DinnerError) as exc:
            editions.create_edition(user, 'magnolia', {'event_date': value})
        assert exc.value.message == message
    assert DinnerEvent.query.count() == 1


def test_reservation_goes_to_current_edition(fake_mp, monkeypatch):
    make_event()
    second = _second()
    _today(monkeypatch, date(2026, 12, 12))
    reservation = reservations.create('magnolia', payload(second))
    assert reservation.event_id == second.id


def test_old_reservation_status_still_works(fake_mp):
    first = make_event()
    old = reservations.create('magnolia', payload(first))
    editions.create_edition(make_user('admin@galia.test', role='admin'), 'magnolia', {'event_date': '2027-01-15'})
    found = reservations.by_code(old.code)
    assert found.id == old.id
    assert reservations.public_dict(found)['event_date'] == '2026-12-11'
    assert found.total == Decimal('125000')


def test_public_event_resolves_current_edition(fake_mp, monkeypatch):
    from flask import current_app
    make_event()
    _second()
    client = current_app.test_client()
    _today(monkeypatch, date(2026, 12, 12))
    data = client.get('/api/public/dinner/magnolia').get_json()
    assert data['event_date'] == '2027-01-15' and data['upcoming'] is True
    _today(monkeypatch, date(2027, 2, 1))
    data = client.get('/api/public/dinner/magnolia').get_json()
    assert data['upcoming'] is False and data['reservations_open'] is False


def test_admin_editions_list_and_create(fake_mp):
    from flask import current_app
    from dinner_helpers import auth_headers
    make_event()
    client = current_app.test_client()
    admin = auth_headers(client, make_user('admin@test.com', role='admin'))
    url = '/api/v1/dinner/series/magnolia/editions'
    response = client.post(url, json={'event_date': '2027-01-15'}, headers=admin)
    assert response.status_code == 201
    assert response.get_json()['slug'] == 'magnolia-2027-01-15'
    assert response.get_json()['series'] == 'magnolia'
    assert client.post(url, json={'event_date': '2027-01-15'}, headers=admin).status_code == 400
    rows = client.get(url, headers=admin).get_json()
    assert [(r['slug'], r['is_current']) for r in rows] == [('magnolia', True), ('magnolia-2027-01-15', False)]
    employee = auth_headers(client, make_user('emp@test.com'))
    assert client.get(url, headers=employee).status_code == 403
    assert client.post(url, json={'event_date': '2027-02-15'}, headers=employee).status_code == 403


def _admin_user():
    return make_user('admin@galia.test', role='admin')


def test_create_edition_must_be_after_last(pos_app):
    make_event()
    with pytest.raises(DinnerError) as exc:
        editions.create_edition(_admin_user(), 'magnolia', {'event_date': '2026-12-05'})
    assert exc.value.message == 'La nueva fecha tiene que ser posterior a la última cena'


def test_move_date_cannot_cross_other_edition_or_go_past(pos_app):
    from app.services.dinner import admin
    user = _admin_user()
    first = make_event()
    second = _second()
    with pytest.raises(DinnerError) as exc:
        admin.update_event(user, second, {'event_date': '2026-12-05'})
    assert exc.value.message == 'No se puede pasar la cena antes o después de otra fecha'
    with pytest.raises(DinnerError) as exc:
        admin.update_event(user, first, {'event_date': '2026-12-01'})
    assert exc.value.message == 'La fecha no puede ser pasada'
    assert admin.update_event(user, second, {'event_date': '2027-01-20'}).event_date == date(2027, 1, 20)
    # Guardar los demás datos de una edición pasada reenvía su fecha sin cambios: no se rechaza.
    assert admin.update_event(user, first, {'event_date': '2026-12-11', 'address': 'Galia'}).address == 'Galia'


def test_slug_taken_gets_suffix(pos_app):
    from app.services.dinner import admin
    user = _admin_user()
    make_event()
    moved = editions.create_edition(user, 'magnolia', {'event_date': '2027-01-15'})
    admin.update_event(user, moved, {'event_date': '2027-01-10'})
    again = editions.create_edition(user, 'magnolia', {'event_date': '2027-01-15'})
    assert again.slug == 'magnolia-2027-01-15-2'


def test_duplicate_date_race_is_a_clean_error(pos_app, monkeypatch):
    user = _admin_user()
    make_event()
    editions.create_edition(user, 'magnolia', {'event_date': '2027-01-15'})
    monkeypatch.setattr(editions, 'check_date_free', lambda *a, **k: None)  # como si dos pedidos pasaran juntos
    monkeypatch.setattr(editions, '_check_after_last', lambda *a, **k: None)
    with pytest.raises(DinnerError) as exc:
        editions.create_edition(user, 'magnolia', {'event_date': '2027-01-15'})
    assert exc.value.message == 'Ya hay una cena ese día'


def test_today_is_the_business_day():
    # 02:30 UTC del 12/12 son las 23:30 del 11/12; a las 05:00 de Argentina sigue siendo la noche de la cena.
    assert editions.business_today(datetime(2026, 12, 12, 2, 30)) == date(2026, 12, 11)
    assert editions.business_today(datetime(2026, 12, 12, 8, 0)) == date(2026, 12, 11)
    assert editions.business_today(datetime(2026, 12, 12, 10, 0)) == date(2026, 12, 12)
