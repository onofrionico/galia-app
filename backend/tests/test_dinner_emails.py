import smtplib

import pytest

from app.extensions import db

from app.services.dinner import emails, reservations
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import fake_mp, make_event, pos_app  # noqa: F401
from test_dinner_reservations import payload


class FakeSMTP:
    sent = []
    fail = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, message):
        if FakeSMTP.fail:
            raise smtplib.SMTPException('caído')
        FakeSMTP.sent.append(message)


@pytest.fixture
def smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.fail = [], False
    monkeypatch.setattr(smtplib, 'SMTP', FakeSMTP)
    for key, value in {'SMTP_HOST': 'smtp.gmail.com', 'SMTP_PORT': '587', 'SMTP_USER': 'galia@gmail.com',
                       'SMTP_PASSWORD': 'app-pass'}.items():
        monkeypatch.setenv(key, value)
    return FakeSMTP


def confirmed(event):
    reservation = reservations.create('magnolia', payload(event))
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    return reservation


def _text(message):
    return message.get_body(preferencelist=('plain',)).get_content()


def test_apply_payment_sends_email(fake_mp, smtp):
    reservation = confirmed(make_event())
    assert len(smtp.sent) == 1
    assert smtp.sent[0]['To'] == 'sofia@mail.com'
    assert reservation.email_sent_at is not None


def test_confirmation_sent_once(fake_mp, smtp):
    reservation = confirmed(make_event())
    assert emails.send_confirmation(reservation) is False
    assert len(smtp.sent) == 1
    assert emails.send_confirmation(reservation, force=True) is True
    assert len(smtp.sent) == 2


def test_confirmation_contents(fake_mp, smtp):
    reservation = confirmed(make_event())
    message = smtp.sent[0]
    assert reservation.code in message['Subject']
    text = _text(message)
    assert reservation.code in text
    assert 'viernes 11 de diciembre' in text
    assert '21:00' in text
    assert 'Seña pagada: $62500' in text
    assert 'Saldo a pagar en la cena: $62500' in text
    assert 'El postre se elige en la cena' in text
    assert message.get_body(preferencelist=('html',)) is not None


def test_without_smtp_config_does_not_fail(fake_mp, monkeypatch):
    monkeypatch.delenv('SMTP_HOST', raising=False)
    reservation = confirmed(make_event())
    assert reservation.status == 'confirmada'
    assert reservation.email_sent_at is None
    assert reservation.email_error == 'SMTP sin configurar'


def test_smtp_error_keeps_reservation_confirmed(fake_mp, smtp):
    smtp.fail = True
    reservation = confirmed(make_event())
    assert reservation.status == 'confirmada'
    assert reservation.email_sent_at is None
    assert 'caído' in reservation.email_error


def test_confirmation_shows_kids_menu(fake_mp, smtp):
    from dinner_helpers import kid_payload
    event = make_event(kids_menu_price='25000')
    body = payload(event, n=1)
    body['guests'].append(kid_payload(event))
    reservation = reservations.create('magnolia', body)
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    assert 'Menú infantil · Milanesa con papas' in _text(smtp.sent[0])


def _cancel(reservation, refund):
    from app.models import User
    from app.services.dinner import admin
    user = User(email='caja@galia.test', role='admin', is_active=True)
    user.set_password('x')
    db.session.add(user)
    db.session.commit()
    return admin.cancel(user, reservation.id, 'Pidió cancelar', refund_deposit=refund)


def test_cancellation_email_with_refund(fake_mp, smtp):
    reservation = confirmed(make_event())
    _cancel(reservation, True)
    assert len(smtp.sent) == 2
    message = smtp.sent[1]
    assert 'cancelada' in message['Subject'] and reservation.code in message['Subject']
    text = _text(message)
    assert 'Te devolvemos la seña de $62500' in text
    assert 'Pidió cancelar' not in text
    assert message.get_body(preferencelist=('html',)) is not None
    assert reservation.cancel_email_sent_at is not None


def test_cancellation_email_without_refund(fake_mp, smtp):
    reservation = confirmed(make_event())
    _cancel(reservation, False)
    text = _text(smtp.sent[1])
    assert 'La seña de $62500 no tiene devolución' in text
    assert 'Te devolvemos' not in text


def test_cancellation_email_failure_keeps_cancellation(fake_mp, smtp):
    reservation = confirmed(make_event())
    smtp.fail = True
    _cancel(reservation, True)
    assert reservation.status == 'cancelada'
    assert reservation.cancel_email_sent_at is None
    assert 'caído' in reservation.cancel_email_error


def test_unpaid_cancellation_sends_no_email(fake_mp, smtp):
    reservation = reservations.create('magnolia', payload(make_event()))
    _cancel(reservation, None)
    assert smtp.sent == []
