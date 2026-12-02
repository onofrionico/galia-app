"""Mail de confirmación de la reserva. Nunca cambia el estado de la reserva: si falla, queda el error para reenviar."""
import logging
import threading
from datetime import datetime

from flask import current_app, render_template

from app.extensions import db
from app.services import mailer
from app.services.dinner.format import long_date, money

logger = logging.getLogger(__name__)


def _guest_lines(reservation):
    lines = []
    for guest in reservation.guests:
        extras = [label for flag, label in ((guest.pairing, 'con maridaje'), (guest.gluten_free, 'sin TACC'),
                                            (guest.vegetarian, 'vegetariano')) if flag]
        if guest.allergies:
            extras.append(f'alergias: {guest.allergies}')
        lines.append({'position': guest.position, 'starter': guest.starter_label, 'main': guest.main.name,
                      'extras': ', '.join(extras)})
    return lines


def _context(reservation):
    event = reservation.event
    return {'event': event, 'reservation': reservation, 'first_name': reservation.name.split()[0],
            'date': long_date(event.event_date), 'slot': reservation.slot.label, 'guests': _guest_lines(reservation),
            'includes': event.includes or [], 'total': money(reservation.total),
            'deposit': money(reservation.paid_amount or reservation.deposit),
            'balance': money(reservation.total - reservation.deposit),
            'address': event.address or 'Galia Café, Luján'}


def send_cancellation(reservation):
    """Avisa la cancelación y qué pasa con la seña. Si falla, la cancelación igual queda hecha."""
    event = reservation.event
    context = {'event': event, 'reservation': reservation, 'first_name': reservation.name.split()[0],
               'date': long_date(event.event_date), 'slot': reservation.slot.label,
               'deposit': money(reservation.paid_amount or reservation.deposit),
               'refunded': reservation.deposit_refunded is True}
    subject = f'Tu reserva para {event.name} fue cancelada — {reservation.code}'
    try:
        mailer.send_mail(reservation.email, subject, render_template('dinner/cancellation.html', **context),
                         render_template('dinner/cancellation.txt', **context))
    except mailer.MailError as exc:
        logger.warning('No se pudo mandar el mail de cancelación de la reserva %s: %s', reservation.code, exc)
        reservation.cancel_email_error = str(exc)[:255]
        db.session.commit()
        return False
    reservation.cancel_email_sent_at = datetime.utcnow()
    reservation.cancel_email_error = None
    db.session.commit()
    return True


def send_confirmation(reservation, force=False):
    """True si se mandó. Sin `force`, no reenvía una reserva que ya tiene el mail mandado."""
    if reservation.email_sent_at is not None and not force:
        return False
    context = _context(reservation)
    subject = f'Tu reserva para {reservation.event.name} está confirmada — {reservation.code}'
    try:
        mailer.send_mail(reservation.email, subject, render_template('dinner/confirmation.html', **context),
                         render_template('dinner/confirmation.txt', **context))
    except mailer.MailError as exc:
        logger.warning('No se pudo mandar el mail de la reserva %s: %s', reservation.code, exc)
        reservation.email_error = str(exc)[:255]
        db.session.commit()
        return False
    reservation.email_sent_at = datetime.utcnow()
    reservation.email_error = None
    db.session.commit()
    return True


def send_confirmation_in_background(reservation):
    """Manda la confirmación en otro hilo para no tener ocupado el pedido mientras responde el SMTP.

    En tests (o con MAIL_IN_BACKGROUND=False) la manda en el momento. Devuelve el hilo, o None si fue directo.
    """
    app = current_app._get_current_object()
    if not app.config.get('MAIL_IN_BACKGROUND', not app.config.get('TESTING')):
        send_confirmation(reservation)
        return None
    reservation_id = reservation.id

    def run():
        from app.models.dinner import DinnerReservation
        with app.app_context():
            try:
                fresh = db.session.get(DinnerReservation, reservation_id)
                if fresh is not None:
                    send_confirmation(fresh)
            except Exception:
                db.session.rollback()
                logger.exception('Error mandando en segundo plano el mail de la reserva %s', reservation_id)

    thread = threading.Thread(target=run, name=f'mail-reserva-{reservation_id}', daemon=True)
    thread.start()
    return thread
