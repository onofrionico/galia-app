"""Reservas cargadas a mano desde Galia: las que llegan por WhatsApp, teléfono o en persona.

Mismas reglas de menú, precio y cupo que la landing (el backend recalcula todo), con dos diferencias:
- No hace falta que las reservas estén abiertas al público: alcanza con que la cena no haya pasado y tenga menú.
- Solo el nombre es obligatorio (teléfono y mail, opcionales) y la seña se elige por reserva:
  - `link`: queda `pendiente` con un link de pago de Mercado Pago para mandarle al cliente; los lugares quedan
    apartados las horas que elija el admin y se confirma sola al acreditarse, como las de la landing.
  - `none`: queda `confirmada` sin seña; el total se cobra entero la noche de la cena.
"""
import logging
from datetime import datetime, timedelta
from decimal import Decimal

from app.extensions import db
from app.models.dinner import DinnerChangeLog, DinnerGuest, DinnerReservation
from app.services.dinner import capacity, checkout, codes, editions, emails, pricing, reservations
from app.services.dinner.errors import DinnerError
from app.services.mercadopago import MpRejected, MpUnavailable
from app.services.pos.errors import PosError

logger = logging.getLogger(__name__)

DEPOSIT_MODES = ('link', 'none')
DEFAULT_HOLD_HOURS = 24
MAX_HOLD_HOURS = 72


def _email(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return reservations.normalize_email(value)


def _phone(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return reservations.normalize_phone(value)


def _hold_hours(value):
    if value in (None, ''):
        return DEFAULT_HOLD_HOURS
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not str(value).isdigit():
        raise DinnerError('Las horas del apartado son inválidas')
    hours = int(value)
    if not 1 <= hours <= MAX_HOLD_HOURS:
        raise DinnerError(f'El apartado va de 1 a {MAX_HOLD_HOURS} horas')
    return hours


def create(user, event, payload, now=None):
    """Crea la reserva en esta edición. Devuelve la reserva (con `init_point` si la seña va por link)."""
    payload = payload if isinstance(payload, dict) else {}
    name = reservations._text(payload.get('name'), 120)
    if not name:
        raise DinnerError('Poné el nombre de quien reserva')
    phone = _phone(payload.get('phone'))
    email = _email(payload.get('email'))
    notes = reservations._text(payload.get('notes'), 255)
    mode = payload.get('deposit_mode')
    if mode not in DEPOSIT_MODES:
        raise DinnerError('Elegí cómo se paga la seña')
    hold_hours = _hold_hours(payload.get('hold_hours')) if mode == 'link' else None
    slot = next((s for s in event.slots if s.id == payload.get('slot_id')), None)
    if slot is None:
        raise DinnerError('Elegí un horario')
    if not reservations.has_menu(event):
        raise DinnerError('Cargá al menos una entrada y un principal antes de tomar reservas', 409)
    guests = reservations._guests(event, payload.get('guests'))

    event = capacity.lock_event(event.id)
    now = now or datetime.utcnow()
    if not editions.is_upcoming(event):
        raise DinnerError('Esa cena ya pasó', 409)
    capacity.expire_holds(event, now)
    free = capacity.slot_free(event, slot.id, now)
    if len(guests) > free:
        db.session.commit()
        raise DinnerError(f'En las {slot.label} quedan {free} lugares y la reserva es de {len(guests)} comensales',
                          409, availability=capacity.availability(event, now))
    total, deposit = pricing.totals(event, guests)
    if mode == 'none':
        deposit = Decimal('0.00')
        status, hold_expires_at = 'confirmada', now
    else:
        status, hold_expires_at = 'pendiente', now + timedelta(hours=hold_hours)
    reservation = DinnerReservation(event_id=event.id, slot_id=slot.id, code=codes.new_code(), name=name,
                                    email=email, phone=phone, guests_count=len(guests), total=total,
                                    deposit=deposit, status=status, hold_expires_at=hold_expires_at,
                                    source='manual', created_by=user.id, notes=notes)
    reservation.guests = [DinnerGuest(**guest) for guest in guests]
    db.session.add(reservation)
    db.session.flush()
    db.session.add(DinnerChangeLog(event_id=event.id, user_id=user.id, action='reservation_created_manually',
                                   detail={'code': reservation.code, 'deposit_mode': mode,
                                           'guests': len(guests), 'slot': slot.label}))
    db.session.commit()
    if mode == 'none':
        emails.send_confirmation(reservation)
        return reservation
    try:
        reservation.mp_preference_id, reservation.init_point = checkout.create_preference(reservation, event)
    except (MpUnavailable, MpRejected, PosError):
        logger.exception('No se pudo crear el link de pago de la reserva %s', reservation.code)
        reservation.status = 'vencida'
        db.session.commit()
        raise DinnerError('No pudimos generar el link de Mercado Pago: probá de nuevo o cargala sin seña', 502)
    db.session.commit()
    return reservation
