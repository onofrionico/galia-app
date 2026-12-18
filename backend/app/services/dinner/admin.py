"""Pantalla interna de la cena: resumen, cocina, reservas, cancelaciones, menú y apertura. Todo cambio queda en el historial."""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.dinner import OPTION_COURSES, DinnerChangeLog, DinnerGuest, DinnerOption, DinnerReservation
from app.services.dinner import capacity, editions, emails, event_cash, reservations
from app.services.dinner.errors import DinnerError

EDITABLE_TEXT = {'description': None, 'drink_description': 255, 'address': 255}


def _log(event, user, action, **detail):
    db.session.add(DinnerChangeLog(event_id=event.id, user_id=user.id, action=action, detail=detail or None))


def _text(value, max_len):
    if value is None:
        return None
    if not isinstance(value, str):
        raise DinnerError('Texto inválido')
    value = value.strip()
    if max_len is not None and len(value) > max_len:
        raise DinnerError(f'El texto no puede superar {max_len} caracteres')
    return value or None


def option_dict(option):
    return {'id': option.id, 'course': option.course, 'name': option.name, 'description': option.description,
            'position': option.position, 'is_active': option.is_active}


def summary(event, now=None):
    now = now or datetime.utcnow()
    rows = DinnerReservation.query.filter(DinnerReservation.event_id == event.id,
                                          DinnerReservation.status.in_(('confirmada', 'pendiente'))).all()
    by_slot = {s.id: {'id': s.id, 'label': s.label, 'capacity': s.capacity, 'confirmed': 0, 'held': 0}
               for s in event.slots}
    deposits = Decimal(0)
    for row in rows:
        if row.status == 'confirmada':
            by_slot[row.slot_id]['confirmed'] += row.guests_count
            deposits += row.paid_amount or row.deposit
        elif row.hold_expires_at > now:
            by_slot[row.slot_id]['held'] += row.guests_count
    availability = capacity.availability(event, now)
    free = {s['id']: s['free'] for s in availability['slots']}
    slots = [{**slot, 'free': free[slot['id']]} for slot in by_slot.values()]
    return {'confirmed_seats': sum(s['confirmed'] for s in slots), 'held_seats': sum(s['held'] for s in slots),
            'free_seats': availability['total_free'], 'total_capacity': event.total_capacity,
            'deposits_paid': float(deposits), 'by_slot': slots}


def event_detail(event):
    capacity.expire_holds(event)
    db.session.commit()
    return {'slug': event.slug, 'series': event.series, 'name': event.name, 'description': event.description,
            'event_date': event.event_date.isoformat(), 'address': event.address,
            'drink_description': event.drink_description, 'includes': event.includes or [],
            'menu_price': float(event.menu_price), 'pairing_price': float(event.pairing_price),
            'kids_menu_price': float(event.kids_menu_price) if event.kids_menu_price is not None else None,
            'deposit_percent': event.deposit_percent, 'hold_minutes': event.hold_minutes,
            'reservations_open': event.reservations_open, 'is_open': reservations.is_open(event),
            'product_id': event.product_id,
            'reservations_close_at': event.reservations_close_at.isoformat() + 'Z'
            if event.reservations_close_at else None,
            'options': [option_dict(o) for o in event.options], 'summary': summary(event)}


def _count(items):
    counts = {}
    for name in items:
        counts[name] = counts.get(name, 0) + 1
    return [{'name': name, 'count': count} for name, count in sorted(counts.items())]


def kitchen(event, slot_id=None):
    query = DinnerGuest.query.join(DinnerReservation).filter(DinnerReservation.event_id == event.id,
                                                             DinnerReservation.status == 'confirmada')
    if slot_id:
        query = query.filter(DinnerReservation.slot_id == slot_id)
    guests = query.order_by(DinnerReservation.id, DinnerGuest.position).all()
    adults = [g for g in guests if not g.is_child]
    return {'guests': len(guests), 'starters': _count(g.starter.name for g in adults),
            'mains': _count(g.main.name for g in adults),
            'kids': _count(g.main.name for g in guests if g.is_child),
            'desserts': _count(g.dessert.name for g in guests if g.dessert), 'pairings': sum(1 for g in guests if g.pairing),
            'gluten_free': sum(1 for g in guests if g.gluten_free),
            'vegetarian': sum(1 for g in guests if g.vegetarian),
            'allergies': [{'code': g.reservation.code, 'slot': g.reservation.slot.label, 'guest_position': g.position,
                           'name': g.reservation.name, 'text': g.allergies} for g in guests if g.allergies]}


def reservation_dict(reservation):
    payment = reservation.applied_payment
    # Plata recibida por un monto distinto de la seña: sigue a la vista aunque el apartado venza.
    wrong_amount = (reservation.status in ('pendiente', 'vencida') and reservation.paid_amount is not None
                    and reservation.paid_amount != reservation.deposit)
    return {'id': reservation.id, 'code': reservation.code, 'status': reservation.status,
            'slot': reservation.slot.label, 'slot_id': reservation.slot_id, 'name': reservation.name,
            'email': reservation.email, 'phone': reservation.phone, 'guests_count': reservation.guests_count,
            'guests': [reservations.guest_dict(g) for g in reservation.guests],
            'total': float(reservation.total), 'deposit': float(reservation.deposit),
            'paid_amount': float(reservation.paid_amount) if reservation.paid_amount is not None else None,
            'balance': float(reservations.balance(reservation)), 'mp_payment_id': reservation.mp_payment_id,
            'created_at': reservation.created_at.isoformat() + 'Z',
            'hold_expires_at': reservation.hold_expires_at.isoformat() + 'Z',
            'email_sent_at': reservation.email_sent_at.isoformat() + 'Z' if reservation.email_sent_at else None,
            'email_error': reservation.email_error, 'wrong_amount': wrong_amount,
            'applied_payment_id': reservation.applied_payment_id,
            'applied_sale_number': payment.sale.number if payment is not None and payment.sale else None,
            'cancelled_at': reservation.cancelled_at.isoformat() + 'Z' if reservation.cancelled_at else None,
            'cancel_reason': reservation.cancel_reason, 'deposit_refunded': reservation.deposit_refunded,
            'cancel_email_sent_at': reservation.cancel_email_sent_at.isoformat() + 'Z'
            if reservation.cancel_email_sent_at else None,
            'cancel_email_error': reservation.cancel_email_error,
            'source': reservation.source, 'notes': reservation.notes,
            'created_by': reservation.creator.email if reservation.creator else None,
            'init_point': reservation.init_point if reservation.status == 'pendiente' else None}


def list_reservations(event, status=None, slot_id=None):
    capacity.expire_holds(event)
    db.session.commit()
    query = DinnerReservation.query.filter_by(event_id=event.id)
    if status:
        query = query.filter_by(status=status)
    if slot_id:
        query = query.filter_by(slot_id=slot_id)
    return [reservation_dict(r) for r in query.order_by(DinnerReservation.created_at.desc()).all()]


def _reservation(reservation_id):
    reservation = DinnerReservation.query.filter_by(id=reservation_id).with_for_update().populate_existing().first()
    if reservation is None:
        raise DinnerError('La reserva no existe', 404)
    return reservation


def cancel(user, reservation_id, reason, refund_deposit=None):
    """Cancela con motivo. Con seña pagada hay que decir si se devuelve: se le avisa al cliente por mail."""
    reason = _text(reason, 255)
    if not reason:
        raise DinnerError('Contanos el motivo de la cancelación')
    reservation = _reservation(reservation_id)
    paid = reservation.paid_amount is not None
    if paid and not isinstance(refund_deposit, bool):
        raise DinnerError('Indicá si se devuelve la seña')
    if reservation.status == 'cancelada':
        raise DinnerError('La reserva ya está cancelada', 409)
    if reservation.applied_payment_id is not None:
        raise DinnerError('La seña ya se aplicó en el POS: anulá ese pago antes de cancelar', 409)
    previous = reservation.status
    reservation.status = 'cancelada'
    reservation.cancelled_at = datetime.utcnow()
    reservation.cancelled_by = user.id
    reservation.cancel_reason = reason
    reservation.deposit_refunded = refund_deposit if paid else None
    _log(reservation.event, user, 'reservation_cancelled', code=reservation.code, previous=previous, reason=reason,
         refund_deposit=reservation.deposit_refunded)
    db.session.commit()
    if paid:
        emails.send_cancellation(reservation)
    return reservation


MOVABLE_STATUSES = ('confirmada', 'pendiente', 'pagada_sin_lugar')


def change_slot(user, reservation_id, slot_id, notify=True, now=None):
    """Pasa la reserva a otro horario de la misma cena, solo si ahí hay lugar para todos sus comensales.

    Una `pagada_sin_lugar` que entra en el horario nuevo queda confirmada y recibe el mail de confirmación.
    A una confirmada se le avisa el cambio por mail si `notify`.
    """
    now = now or datetime.utcnow()
    found = db.session.get(DinnerReservation, reservation_id)
    if found is None:
        raise DinnerError('La reserva no existe', 404)
    event = capacity.lock_event(found.event_id)  # serializa contra las reservas que compiten por lugar
    reservation = _reservation(reservation_id)
    if reservation.status not in MOVABLE_STATUSES:
        raise DinnerError('Solo se cambia el horario de una reserva confirmada, pendiente o pagada sin lugar', 409)
    if reservation.status == 'pendiente' and reservation.hold_expires_at <= now:
        raise DinnerError('El apartado de la reserva ya venció', 409)
    new_slot = next((s for s in event.slots if s.id == slot_id), None)
    if new_slot is None:
        raise DinnerError('Ese horario no es de esta cena')
    if new_slot.id == reservation.slot_id:
        raise DinnerError('La reserva ya está en ese horario')
    free = capacity.slot_free(event, new_slot.id, now, exclude_id=reservation.id)
    if reservation.guests_count > free:
        raise DinnerError(f'En las {new_slot.label} quedan {free} lugares y la reserva es de '
                          f'{reservation.guests_count} comensales', 409)
    previous_slot, previous_status = reservation.slot.label, reservation.status
    reservation.slot_id = new_slot.id
    reservation.slot = new_slot
    if previous_status == 'pagada_sin_lugar':
        reservation.status = 'confirmada'
    _log(event, user, 'reservation_slot_changed', code=reservation.code, previous=previous_slot, slot=new_slot.label,
         previous_status=previous_status, notify=bool(notify))
    db.session.commit()
    if previous_status == 'pagada_sin_lugar':
        emails.send_confirmation(reservation, force=True)
    elif previous_status == 'confirmada' and notify:
        emails.send_confirmation(reservation, force=True, slot_changed=True)
    return reservation


def resend_email(user, reservation_id):
    reservation = _reservation(reservation_id)
    if reservation.status != 'confirmada':
        raise DinnerError('Solo se reenvía el mail de una reserva confirmada', 409)
    if not reservation.email:
        raise DinnerError('La reserva no tiene mail', 409)
    _log(reservation.event, user, 'email_resent', code=reservation.code)
    db.session.commit()
    if not emails.send_confirmation(reservation, force=True):
        raise DinnerError(f'No se pudo mandar el mail: {reservation.email_error}', 502)
    return reservation


def _close_at(value):
    if value in (None, ''):
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).replace(tzinfo=None)
    except ValueError:
        raise DinnerError('La fecha de cierre es inválida')


def _price(value):
    """Precio opcional: vacío lo saca (no se ofrece), si no tiene que ser un número mayor a cero."""
    if value in (None, ''):
        return None
    try:
        price = Decimal(str(value)).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        raise DinnerError('El precio es inválido')
    if price <= 0:
        raise DinnerError('El precio tiene que ser mayor a cero')
    return price


def update_event(user, event, body):
    event = capacity.lock_event(event.id)
    changes = {}
    for field, max_len in EDITABLE_TEXT.items():
        if field in body:
            value = _text(body.get(field), max_len)
            if value != getattr(event, field):
                changes[field] = value
                setattr(event, field, value)
    if 'event_date' in body:
        value = editions.parse_event_date(body.get('event_date'))
        editions.check_move(event, value)
        if value != event.event_date:
            changes['event_date'] = value.isoformat()
            event.event_date = value
    if 'reservations_close_at' in body:
        value = _close_at(body.get('reservations_close_at'))
        if value != event.reservations_close_at:
            changes['reservations_close_at'] = value.isoformat() if value else None
            event.reservations_close_at = value
    if 'kids_menu_price' in body:
        value = _price(body.get('kids_menu_price'))
        if value != event.kids_menu_price:
            changes['kids_menu_price'] = float(value) if value is not None else None
            event.kids_menu_price = value
    if 'product_id' in body and event_cash.set_product(event, body.get('product_id')):
        changes['product_id'] = event.product_id
    if 'reservations_open' in body:
        value = body.get('reservations_open') is True
        if value and not reservations.has_menu(event):
            raise DinnerError('Cargá al menos una entrada y un principal antes de abrir', 409)
        if value != event.reservations_open:
            changes['reservations_open'] = value
            event.reservations_open = value
    if changes:
        event.updated_at = datetime.utcnow()
        event.updated_by = user.id
        _log(event, user, 'event_updated', **changes)
    try:
        db.session.commit()
    except IntegrityError:  # dos ediciones movidas al mismo día a la vez: lo frena el índice único
        db.session.rollback()
        raise DinnerError('Ya hay una cena ese día')
    return event


def _option_fields(body, partial):
    fields = {}
    if not partial or 'name' in body:
        name = _text(body.get('name'), 120)
        if not name:
            raise DinnerError('Poné el nombre del plato')
        fields['name'] = name
    if 'description' in body:
        fields['description'] = _text(body.get('description'), 255)
    if 'position' in body:
        try:
            fields['position'] = int(body.get('position'))
        except (TypeError, ValueError):
            raise DinnerError('El orden es inválido')
    if 'is_active' in body:
        fields['is_active'] = body.get('is_active') is True
    return fields


def create_option(user, event, body):
    course = body.get('course')
    if course not in OPTION_COURSES:
        raise DinnerError('Curso inválido')
    fields = _option_fields(body, partial=False)
    fields.setdefault('position', len([o for o in event.options if o.course == course]) + 1)
    option = DinnerOption(event_id=event.id, course=course, is_active=fields.pop('is_active', True), **fields)
    db.session.add(option)
    db.session.flush()
    _log(event, user, 'option_created', option_id=option.id, course=course, name=option.name)
    db.session.commit()
    return option


def _option(option_id):
    option = db.session.get(DinnerOption, option_id)
    if option is None:
        raise DinnerError('El plato no existe', 404)
    return option


def update_option(user, option_id, body):
    option = _option(option_id)
    fields = _option_fields(body, partial=True)
    before = option_dict(option)
    for key, value in fields.items():
        setattr(option, key, value)
    _log(option.event, user, 'option_updated', option_id=option.id,
         changes={k: v for k, v in fields.items() if before.get(k) != v})
    db.session.commit()
    return option


def _used(option):
    return DinnerGuest.query.filter((DinnerGuest.starter_option_id == option.id)
                                    | (DinnerGuest.main_option_id == option.id)).first() is not None


def delete_option(user, option_id):
    option = _option(option_id)
    if _used(option):
        raise DinnerError('Ese plato ya está elegido en alguna reserva: desactivalo en lugar de borrarlo', 409)
    event = option.event
    _log(event, user, 'option_deleted', option_id=option.id, name=option.name)
    db.session.delete(option)
    db.session.flush()
    if event.reservations_open and not reservations.has_menu(event):
        raise DinnerError('Sin ese plato no queda menú completo: cerrá las reservas antes de borrarlo', 409)
    db.session.commit()

