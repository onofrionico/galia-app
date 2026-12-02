"""Ediciones de la cena: cada fecha es un `DinnerEvent` y las de una misma serie comparten la landing.

La edición actual de una serie es la próxima que todavía no pasó (hora Argentina); si pasaron todas, la última.
"""
from datetime import date, datetime

from sqlalchemy import func

from app.extensions import db
from app.models.dinner import DinnerChangeLog, DinnerEvent, DinnerOption, DinnerReservation, DinnerSlot
from app.services.dinner.errors import DinnerError
from app.utils.timezone_utils import get_current_date_argentina

# Lo que se copia de la última edición al crear una nueva (las reservas nunca).
COPIED_FIELDS = ('name', 'description', 'includes', 'drink_description', 'address', 'menu_price', 'pairing_price',
                 'kids_menu_price', 'deposit_percent', 'total_capacity', 'hold_minutes', 'deposit_payment_method_id')


def today():
    return get_current_date_argentina()


def is_upcoming(event):
    return event.event_date >= today()


def _editions(series):
    return DinnerEvent.query.filter_by(series=series).order_by(DinnerEvent.event_date).all()


def current_edition(series):
    events = _editions(series)
    if not events:
        raise DinnerError('La cena no existe', 404)
    return next((e for e in events if is_upcoming(e)), events[-1])


def parse_event_date(value):
    """Día de la cena en formato AAAA-MM-DD: se muestra en la landing y en los mails."""
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise DinnerError('La fecha de la cena es inválida')


def check_date_free(series, event_date, exclude_id=None):
    query = DinnerEvent.query.filter_by(series=series, event_date=event_date)
    if exclude_id is not None:
        query = query.filter(DinnerEvent.id != exclude_id)
    if query.first() is not None:
        raise DinnerError('Ya hay una cena ese día')


def list_editions(series):
    events = _editions(series)
    if not events:
        raise DinnerError('La cena no existe', 404)
    current = current_edition(series)
    confirmed = dict(db.session.query(DinnerReservation.event_id, func.sum(DinnerReservation.guests_count))
                     .filter(DinnerReservation.status == 'confirmada',
                             DinnerReservation.event_id.in_([e.id for e in events]))
                     .group_by(DinnerReservation.event_id).all())
    return [{'slug': e.slug, 'event_date': e.event_date.isoformat(), 'is_current': e.id == current.id,
             'reservations_open': e.reservations_open, 'confirmed_seats': int(confirmed.get(e.id) or 0)}
            for e in events]


def create_edition(user, series, body):
    """Nueva fecha copiando textos, precios, horarios y platos activos de la última edición. Arranca cerrada."""
    event_date = parse_event_date((body or {}).get('event_date'))
    events = _editions(series)
    if not events:
        raise DinnerError('La cena no existe', 404)
    if event_date < today():
        raise DinnerError('La fecha no puede ser pasada')
    check_date_free(series, event_date)
    last = events[-1]
    copied = {field: getattr(last, field) for field in COPIED_FIELDS}
    copied['includes'] = list(last.includes or [])  # lista propia: editar una edición no toca la otra
    edition = DinnerEvent(slug=f'{series}-{event_date.isoformat()}', series=series, event_date=event_date,
                          reservations_open=False, reservations_close_at=None, updated_at=datetime.utcnow(),
                          updated_by=user.id, **copied)
    db.session.add(edition)
    db.session.flush()
    for slot in last.slots:
        db.session.add(DinnerSlot(event_id=edition.id, label=slot.label, capacity=slot.capacity,
                                  position=slot.position))
    for option in last.options:
        if option.is_active:
            db.session.add(DinnerOption(event_id=edition.id, course=option.course, name=option.name,
                                        description=option.description, position=option.position, is_active=True))
    db.session.add(DinnerChangeLog(event_id=edition.id, user_id=user.id, action='edition_created',
                                   detail={'from': last.slug, 'event_date': event_date.isoformat()}))
    db.session.commit()
    return edition
