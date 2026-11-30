from datetime import datetime, timedelta
from decimal import Decimal

from app.extensions import db
from app.models.dinner import DinnerReservation
from app.services.dinner import capacity
from dinner_helpers import make_event, pos_app, slot  # noqa: F401

_n = iter(range(10000))


def add(event, label, guests, status='confirmada', hold=timedelta(minutes=10)):
    reservation = DinnerReservation(event_id=event.id, slot_id=slot(event, label).id, code=f'MAG-{next(_n):06d}',
                                    name='Ana', email='a@b.com', phone='+541155551234', guests_count=guests,
                                    total=Decimal('1'), deposit=Decimal('1'), status=status,
                                    hold_expires_at=datetime.utcnow() + hold)
    db.session.add(reservation)
    db.session.commit()
    return reservation


def free(event, label):
    return next(s['free'] for s in capacity.availability(event)['slots'] if s['label'] == label)


def test_slot_free_counts_confirmed_and_live_holds(pos_app):
    event = make_event()
    add(event, '20:30', 10)
    add(event, '20:30', 3, status='pendiente')
    assert free(event, '20:30') == 2


def test_expired_holds_release_seats(pos_app):
    event = make_event()
    expired = add(event, '20:30', 4, status='pendiente', hold=timedelta(minutes=-1))
    assert capacity.expire_holds(event) == 1
    db.session.commit()
    assert expired.status == 'vencida'
    assert free(event, '20:30') == 15


def test_total_cap_limits_slots(pos_app):
    event = make_event()
    for label in ('20:30', '21:00', '21:30'):
        add(event, label, 15)
    availability = capacity.availability(event)
    assert availability['total_free'] == 5
    assert free(event, '22:00') == 5
    assert free(event, '20:30') == 0
