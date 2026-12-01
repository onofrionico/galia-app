"""Lugares de la cena: ocupan las reservas confirmadas y las pendientes con el apartado vigente."""
from datetime import datetime

from sqlalchemy import func, or_, and_

from app.extensions import db
from app.models.dinner import DinnerEvent, DinnerReservation


def _now(now):
    return now or datetime.utcnow()


def expire_holds(event, now=None):
    """Pasa a `vencida` las pendientes con el apartado vencido. No hace commit."""
    expired = DinnerReservation.query.filter(DinnerReservation.event_id == event.id,
                                             DinnerReservation.status == 'pendiente',
                                             DinnerReservation.hold_expires_at <= _now(now)).all()
    for reservation in expired:
        reservation.status = 'vencida'
    if expired:
        db.session.flush()
    return len(expired)


def _occupying(now):
    return or_(DinnerReservation.status == 'confirmada',
               and_(DinnerReservation.status == 'pendiente', DinnerReservation.hold_expires_at > now))


def used_by_slot(event, now=None, exclude_id=None):
    query = db.session.query(DinnerReservation.slot_id, func.coalesce(func.sum(DinnerReservation.guests_count), 0)) \
        .filter(DinnerReservation.event_id == event.id, _occupying(_now(now)))
    if exclude_id is not None:
        query = query.filter(DinnerReservation.id != exclude_id)
    return {slot_id: int(used) for slot_id, used in query.group_by(DinnerReservation.slot_id).all()}


def availability(event, now=None, exclude_id=None):
    """{'total_free', 'slots': [{'id', 'label', 'free'}]}; free = min(libres del horario, libres del total)."""
    used = used_by_slot(event, now, exclude_id)
    total_free = max(event.total_capacity - sum(used.values()), 0)
    slots = [{'id': s.id, 'label': s.label, 'capacity': s.capacity,
              'free': max(min(s.capacity - used.get(s.id, 0), total_free), 0)} for s in event.slots]
    return {'total_free': total_free, 'slots': slots}


def pending_seats_by_ip(event, client_ip, now=None):
    """Lugares que `client_ip` tiene apartados sin pagar (pendientes con el apartado vigente)."""
    total = db.session.query(func.coalesce(func.sum(DinnerReservation.guests_count), 0)).filter(
        DinnerReservation.event_id == event.id, DinnerReservation.client_ip == client_ip,
        DinnerReservation.status == 'pendiente', DinnerReservation.hold_expires_at > _now(now)).scalar()
    return int(total or 0)


def slot_free(event, slot_id, now=None, exclude_id=None):
    return next((s['free'] for s in availability(event, now, exclude_id)['slots'] if s['id'] == slot_id), 0)


def lock_event(event_id):
    """El evento con su fila bloqueada (SELECT ... FOR UPDATE): serializa las reservas que compiten por lugar."""
    return DinnerEvent.query.filter_by(id=event_id).with_for_update().populate_existing().first()
