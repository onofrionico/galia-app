from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.dinner import DinnerGuest, DinnerReservation
from dinner_helpers import make_event, pos_app, slot  # noqa: F401


def _reservation(event, code, **kw):
    values = dict(event_id=event.id, slot_id=slot(event, '21:00').id, code=code, name='Ana', email='ana@mail.com',
                  phone='+5491155551234', guests_count=1, total=Decimal('55000'), deposit=Decimal('27500'),
                  status='pendiente', hold_expires_at=datetime.utcnow() + timedelta(minutes=15))
    values.update(kw)
    return DinnerReservation(**values)


def test_event_with_slots_and_options(pos_app):
    event = make_event()
    assert [s.label for s in event.slots] == ['20:30', '21:00', '21:30', '22:00']
    assert {s.capacity for s in event.slots} == {15}
    assert event.menu_price == Decimal('55000')
    assert len([o for o in event.options if o.course == 'entrada']) == 2


def test_reservation_code_unique(pos_app):
    event = make_event()
    db.session.add(_reservation(event, 'MAG-AAAAAA'))
    db.session.commit()
    db.session.add(_reservation(event, 'MAG-AAAAAA'))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_guests_ordered_by_position(pos_app):
    event = make_event()
    reservation = _reservation(event, 'MAG-BBBBBB', guests_count=2)
    db.session.add(reservation)
    db.session.flush()
    starter = event.options[0].id
    main = event.options[2].id
    for position in (2, 1):
        db.session.add(DinnerGuest(reservation_id=reservation.id, position=position, starter_option_id=starter,
                                   main_option_id=main, pairing=False, gluten_free=False, vegetarian=False))
    db.session.commit()
    db.session.refresh(reservation)
    assert [g.position for g in reservation.guests] == [1, 2]
