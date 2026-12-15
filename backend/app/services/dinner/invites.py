"""Invitación a Mis cafecitos para quienes reservaron la cena.

La manda el admin a mano desde la pantalla de la cena. Va solo a reservas confirmadas, una vez por mail (aunque haya
reservado varias ediciones) y nunca a quien ya tiene cuenta. No crea cuentas: la persona se registra si quiere.
"""
import logging
from datetime import datetime

from flask import render_template
from sqlalchemy import func

from app.extensions import db
from app.models.dinner import DinnerChangeLog, DinnerReservation
from app.models.loyalty import Customer
from app.services import mailer
from app.services.dinner.checkout import carta_url

logger = logging.getLogger(__name__)


def _key(email):
    return (email or '').strip().lower()


def _already_invited():
    rows = db.session.query(DinnerReservation.email).filter(DinnerReservation.loyalty_invite_sent_at.isnot(None))
    return {_key(email) for (email,) in rows}


def _customers(emails):
    if not emails:
        return set()
    rows = db.session.query(func.lower(Customer.email)).filter(func.lower(Customer.email).in_(emails))
    return {email for (email,) in rows}


def pending(event):
    """{email normalizado: [reservas confirmadas de la edición]} de quienes todavía no están invitados ni tienen cuenta."""
    by_email = {}
    for reservation in DinnerReservation.query.filter_by(event_id=event.id, status='confirmada') \
            .order_by(DinnerReservation.id).all():
        by_email.setdefault(_key(reservation.email), []).append(reservation)
    skip = _already_invited() | _customers(list(by_email))
    return {email: rows for email, rows in by_email.items() if email and email not in skip}


def summary(event):
    confirmed = {_key(r.email) for r in DinnerReservation.query.filter_by(event_id=event.id, status='confirmada')}
    confirmed.discard('')  # las cargadas a mano sin mail
    return {'pending': len(pending(event)), 'customers': len(_customers(list(confirmed))),
            'confirmed_emails': len(confirmed)}


def _send(reservation):
    context = {'first_name': reservation.name.split()[0], 'event': reservation.event,
               'signup_url': f'{carta_url()}/cafecitos'}
    mailer.send_mail(reservation.email, 'Sumate a Mis cafecitos de Galia',
                     render_template('dinner/loyalty_invite.html', **context),
                     render_template('dinner/loyalty_invite.txt', **context))


def send(user, event):
    """Manda las invitaciones pendientes. Si un mail falla, sigue con los demás y ese queda para el próximo intento."""
    sent, failed = 0, 0
    for rows in pending(event).values():
        try:
            _send(rows[0])
        except mailer.MailError as exc:
            logger.warning('No se pudo mandar la invitación a Mis cafecitos de la reserva %s: %s', rows[0].code, exc)
            failed += 1
            continue
        now = datetime.utcnow()
        for reservation in rows:
            reservation.loyalty_invite_sent_at = now
        db.session.commit()
        sent += 1
    db.session.add(DinnerChangeLog(event_id=event.id, user_id=user.id, action='loyalty_invites_sent',
                                   detail={'sent': sent, 'failed': failed}))
    db.session.commit()
    return {'sent': sent, 'failed': failed, **summary(event)}
