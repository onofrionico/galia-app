"""Reservas de la cena: crear con lugares apartados, confirmar con el pago de Mercado Pago y consultar."""
import logging
import re
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.dinner import COURSES, KIDS_COURSE, DinnerEvent, DinnerGuest, DinnerReservation, KIDS_COURSES
from app.services.dinner import capacity, checkout, codes, editions, emails, pricing
from app.services.dinner.errors import DinnerError
from app.services.mercadopago import MpRejected, MpUnavailable
from app.services.pos.errors import PosError

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
MAX_ALLERGIES = 255


def _text(value, max_len):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value[:max_len] if value else None


def normalize_email(value):
    email = (_text(value, 255) or '').lower()
    if not EMAIL_RE.match(email):
        raise DinnerError('Revisá el mail')
    return email


def normalize_phone(value):
    raw = _text(value, 40) or ''
    digits = re.sub(r'\D', '', raw)
    if not 8 <= len(digits) <= 15:
        raise DinnerError('Revisá el teléfono')
    return ('+' if raw.startswith('+') else '') + digits


def get_event(slug):
    event = DinnerEvent.query.filter_by(slug=slug).first()
    if event is None:
        raise DinnerError('La cena no existe', 404)
    return event


def has_menu(event):
    active = {o.course for o in event.options if o.is_active}
    return all(course in active for course in COURSES)


def offers_kids_menu(event):
    return event.kids_menu_price is not None and any(o.is_active and o.course == KIDS_COURSE for o in event.options)


def _kids_options(event, course):
    """Opciones activas de un curso del menú infantil (vacío si no hay)."""
    return [o for o in event.options if o.is_active and o.course == course]


def _gluten_free_courses(event):
    """(entrada, principal, postre) para un comensal sin TACC: el curso sin TACC si tiene opciones activas;
    si no, el común para entrada y principal, y sin postre a elegir."""
    active = {o.course for o in event.options if o.is_active}
    return ('sin_tacc_entrada' if 'sin_tacc_entrada' in active else 'entrada',
            'sin_tacc' if 'sin_tacc' in active else 'principal',
            'sin_tacc_postre' if 'sin_tacc_postre' in active else None)


def _regular_courses(event):
    """(entrada, principal, postre) del menú común: postre a elegir solo si hay opciones de postre activas."""
    has_dessert = any(o.is_active and o.course == 'postre' for o in event.options)
    return ('entrada', 'principal', 'postre' if has_dessert else None)


def is_open(event, now=None):
    now = now or datetime.utcnow()
    closed_by_date = event.reservations_close_at is not None and now >= event.reservations_close_at
    return (bool(event.reservations_open) and not closed_by_date and editions.is_upcoming(event)
            and has_menu(event))


def _bool(value):
    return value is True


def _guests(event, raw):
    if not isinstance(raw, list) or not raw:
        raise DinnerError('Elegí cuántos comensales son')
    options = {o.id: o for o in event.options if o.is_active}
    guests = []
    for position, item in enumerate(raw, start=1):
        item = item if isinstance(item, dict) else {}
        is_child = _bool(item.get('is_child'))
        main = options.get(item.get('main_option_id'))
        if is_child:
            if not offers_kids_menu(event):
                raise DinnerError('El menú infantil no está disponible')
            if main is None or main.course != KIDS_COURSE:
                raise DinnerError(f'Elegí el plato principal del menú infantil del comensal {position}')
            # Entrada infantil: obligatoria si hay opciones cargadas
            kids_starters = _kids_options(event, 'infantil_entrada')
            if kids_starters:
                starter = options.get(item.get('starter_option_id'))
                if starter is None or starter.course != 'infantil_entrada':
                    raise DinnerError(f'Elegí la entrada del menú infantil del comensal {position}')
            else:
                starter = None
            # Postre infantil: obligatorio si hay opciones cargadas
            kids_desserts = _kids_options(event, 'infantil_postre')
            if kids_desserts:
                dessert = options.get(item.get('dessert_option_id'))
                if dessert is None or dessert.course != 'infantil_postre':
                    raise DinnerError(f'Elegí el postre del menú infantil del comensal {position}')
            else:
                dessert = None
        else:
            gluten_free = _bool(item.get('gluten_free'))
            starter_course, main_course, dessert_course = (_gluten_free_courses(event) if gluten_free
                                                           else _regular_courses(event))
            suffix = ' sin TACC' if gluten_free else ''
            starter = options.get(item.get('starter_option_id'))
            if starter is None or starter.course != starter_course:
                raise DinnerError(f'Elegí la entrada{suffix} del comensal {position}')
            if main is None or main.course != main_course:
                raise DinnerError(f'Elegí el plato principal{suffix} del comensal {position}')
            if dessert_course:
                dessert = options.get(item.get('dessert_option_id'))
                if dessert is None or dessert.course != dessert_course:
                    raise DinnerError(f'Elegí el postre{suffix} del comensal {position}')
            else:
                dessert = None
        guests.append({'position': position, 'is_child': is_child,
                       'starter_option_id': starter.id if starter else None, 'main_option_id': main.id,
                       'dessert_option_id': dessert.id if dessert else None,
                       'pairing': _bool(item.get('pairing')) and not is_child,
                       'gluten_free': _bool(item.get('gluten_free')),
                       'vegetarian': _bool(item.get('vegetarian')),
                       'allergies': _text(item.get('allergies'), MAX_ALLERGIES)})
    return guests


def _by_request_id(request_id):
    """La reserva ya creada con ese identificador (reintento de la misma), si todavía se puede pagar."""
    if request_id is None:
        return None
    reservation = DinnerReservation.query.filter_by(client_request_id=request_id).first()
    if reservation is not None and (reservation.status != 'pendiente' or not reservation.init_point):
        raise DinnerError('Esa reserva ya no se puede pagar: volvé a reservar', 409, code=reservation.code)
    return reservation


def create(series, payload):
    """Reserva en la edición actual de la serie (la landing nunca reserva en una fecha pasada)."""
    payload = payload if isinstance(payload, dict) else {}
    request_id = _text(payload.get('client_request_id'), 64)
    existing = _by_request_id(request_id)
    if existing is not None:
        return existing
    event = editions.current_edition(series)
    name = _text(payload.get('name'), 120)
    if not name:
        raise DinnerError('Contanos tu nombre')
    email = normalize_email(payload.get('email'))
    phone = normalize_phone(payload.get('phone'))
    slot = next((s for s in event.slots if s.id == payload.get('slot_id')), None)
    if slot is None:
        raise DinnerError('Elegí un horario')
    guests = _guests(event, payload.get('guests'))

    event = capacity.lock_event(event.id)
    now = datetime.utcnow()
    if not is_open(event, now):
        raise DinnerError('Las reservas están cerradas', 409)
    capacity.expire_holds(event, now)
    if len(guests) > capacity.slot_free(event, slot.id, now):
        availability = capacity.availability(event, now)
        db.session.commit()
        raise DinnerError('No quedan lugares suficientes en ese horario', 409, availability=availability)
    total, deposit = pricing.totals(event, guests)
    reservation = DinnerReservation(event_id=event.id, slot_id=slot.id, code=codes.new_code(),
                                    client_request_id=request_id, name=name, email=email, phone=phone,
                                    guests_count=len(guests), total=total, deposit=deposit, status='pendiente',
                                    hold_expires_at=now + timedelta(minutes=event.hold_minutes))
    reservation.guests = [DinnerGuest(**guest) for guest in guests]
    db.session.add(reservation)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        existing = _by_request_id(request_id)
        if existing is not None:
            return existing
        raise
    try:
        reservation.mp_preference_id, reservation.init_point = checkout.create_preference(reservation, event)
    except (MpUnavailable, MpRejected, PosError):
        logger.exception('No se pudo crear la preferencia de la reserva %s', reservation.code)
        reservation.status = 'vencida'
        # El intento queda registrado, pero libera el identificador: el 502 le dice al cliente que no hubo
        # pago, así que el reintento con el mismo identificador tiene que crear una reserva nueva.
        reservation.client_request_id = None
        db.session.commit()
        raise DinnerError('No pudimos generar el pago, probá de nuevo', 502)
    db.session.commit()
    return reservation


def _locked(reservation_id):
    return DinnerReservation.query.filter_by(id=reservation_id).with_for_update().populate_existing().first()


def apply_payment(payment):
    """Aplica un pago consultado a Mercado Pago. Idempotente. Devuelve la reserva o None si no es de una."""
    reference = (payment or {}).get('external_reference')
    found = DinnerReservation.query.filter_by(code=reference).first() if reference else None
    if found is None:
        return None
    event = capacity.lock_event(found.event_id)
    reservation = _locked(found.id)
    if reservation.status in ('confirmada', 'pagada_sin_lugar', 'cancelada'):
        db.session.commit()
        return reservation
    status = payment.get('status')
    if status != 'approved':
        if reservation.mp_payment_id is None:
            reservation.mp_payment_status = status
        db.session.commit()
        return reservation
    now = datetime.utcnow()
    amount = Decimal(str(payment.get('transaction_amount') or 0)).quantize(Decimal('0.01'))
    payment_id = str(payment.get('id'))
    reservation.mp_payment_id = payment_id
    reservation.mp_payment_status = status
    reservation.paid_amount = amount
    reservation.paid_at = now
    if amount != reservation.deposit:
        logger.warning('Pago %s de la reserva %s por %s (seña %s)', payment_id, reservation.code, amount,
                       reservation.deposit)
        db.session.commit()
        return reservation
    held = reservation.status == 'pendiente' and reservation.hold_expires_at > now
    if held or reservation.guests_count <= capacity.slot_free(event, reservation.slot_id, now,
                                                                exclude_id=reservation.id):
        reservation.status = 'confirmada'
    else:
        reservation.status = 'pagada_sin_lugar'
    db.session.commit()
    if reservation.status == 'confirmada':
        emails.send_confirmation(reservation)
    return reservation


def sync_from_mp(reservation):
    """Respaldo del aviso: si la reserva sigue sin confirmar, busca sus pagos en Mercado Pago."""
    if reservation.status not in ('pendiente', 'vencida'):
        return reservation
    try:
        payments = checkout.client().search_payments_by_reference(reservation.code)
    except (MpUnavailable, MpRejected, PosError):
        logger.exception('No se pudieron consultar los pagos de la reserva %s', reservation.code)
        return reservation
    approved = next((p for p in payments if p.get('status') == 'approved'), None)
    if approved is not None:
        apply_payment(approved)
        db.session.refresh(reservation)
    return reservation


def by_code(code):
    code = code.strip().upper() if isinstance(code, str) else ''
    reservation = DinnerReservation.query.filter_by(code=code).first() if code else None
    if reservation is None:
        raise DinnerError('No encontramos esa reserva', 404)
    return reservation


def balance(reservation):
    return reservation.total - reservation.deposit


def guest_dict(guest):
    return {'position': guest.position, 'is_child': guest.is_child, 'starter': guest.starter_label,
            'main': guest.main.name, 'dessert': guest.dessert.name if guest.dessert else None,
            'pairing': guest.pairing, 'gluten_free': guest.gluten_free, 'vegetarian': guest.vegetarian,
            'allergies': guest.allergies}


def public_dict(reservation):
    return {'code': reservation.code, 'status': reservation.status, 'first_name': reservation.name.split()[0],
            'slot': reservation.slot.label, 'event_date': reservation.event.event_date.isoformat(),
            'guests_count': reservation.guests_count, 'guests': [guest_dict(g) for g in reservation.guests],
            'total': float(reservation.total), 'deposit': float(reservation.deposit),
            'balance': float(balance(reservation)),
            'hold_expires_at': reservation.hold_expires_at.isoformat() + 'Z',
            'init_point': reservation.init_point if reservation.status == 'pendiente' else None}
