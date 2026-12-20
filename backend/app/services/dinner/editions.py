"""Ediciones de la cena: cada fecha es un `DinnerEvent` y las de una misma serie comparten la landing.

La edición actual de una serie es la próxima que todavía no pasó; si pasaron todas, la última. "Hoy" es el día
comercial (corta a las 6 de la mañana): la cena del turno de las 22:00 sigue siendo "hoy" pasada la medianoche.
Las ediciones van siempre en orden: una fecha nueva va después de la última y mover una no la cruza con otra.
"""
from datetime import date, datetime

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.dinner import DinnerChangeLog, DinnerEvent, DinnerOption, DinnerReservation, DinnerSlot
from app.services.dinner.errors import DinnerError
from app.utils.timezone_utils import business_date

# Lo que se copia de la última edición al crear una nueva (las reservas nunca).
COPIED_FIELDS = ('name', 'description', 'includes', 'drink_description', 'address', 'menu_price', 'pairing_price',
                 'kids_menu_price', 'deposit_percent', 'total_capacity', 'hold_minutes', 'deposit_payment_method_id',
                 'product_id')


def business_today(now):
    return business_date(now)


def today():
    return business_today(datetime.utcnow())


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


def _check_after_last(events, event_date):
    if events and event_date <= events[-1].event_date:
        raise DinnerError('La nueva fecha tiene que ser posterior a la última cena')


def check_move(event, new_date):
    """Mover la fecha de una edición: no al pasado, no a un día ocupado y sin cruzar otra edición de la serie."""
    if new_date == event.event_date:
        return
    if new_date < today():
        raise DinnerError('La fecha no puede ser pasada')
    check_date_free(event.series, new_date, exclude_id=event.id)
    low, high = sorted((event.event_date, new_date))
    crossed = DinnerEvent.query.filter(DinnerEvent.series == event.series, DinnerEvent.id != event.id,
                                       DinnerEvent.event_date > low, DinnerEvent.event_date < high).first()
    if crossed is not None:
        raise DinnerError('No se puede pasar la cena antes o después de otra fecha')


def _free_slug(base):
    slug, n = base, 1
    while DinnerEvent.query.filter_by(slug=slug).first() is not None:
        n += 1
        slug = f'{base}-{n}'
    return slug


def list_editions(series):
    events = _editions(series)
    if not events:
        raise DinnerError('La cena no existe', 404)
    current = next((e for e in events if is_upcoming(e)), events[-1])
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
    _check_after_last(events, event_date)
    last = events[-1]
    copied = {field: getattr(last, field) for field in COPIED_FIELDS}
    copied['includes'] = list(last.includes or [])  # lista propia: editar una edición no toca la otra
    edition = DinnerEvent(slug=_free_slug(f'{series}-{event_date.isoformat()}'), series=series, event_date=event_date,
                          reservations_open=False, reservations_close_at=None, updated_at=datetime.utcnow(),
                          updated_by=user.id, **copied)
    db.session.add(edition)
    try:
        db.session.flush()
    except IntegrityError:  # dos pedidos con la misma fecha a la vez: lo frena el índice único (serie, fecha)
        db.session.rollback()
        raise DinnerError('Ya hay una cena ese día')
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
