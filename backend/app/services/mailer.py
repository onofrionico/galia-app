"""Envío de mails por SMTP (Gmail de Galia con contraseña de aplicación). La configuración vive en el entorno."""
import os
import smtplib
from email.message import EmailMessage


class MailError(Exception):
    pass


def configured():
    return all(os.getenv(key) for key in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD'))


def send_mail(to, subject, html, text):
    if not configured():
        raise MailError('SMTP sin configurar')
    user = os.getenv('SMTP_USER')
    message = EmailMessage()
    message['Subject'] = subject
    message['From'] = os.getenv('MAIL_FROM') or f'Galia Café <{user}>'
    message['To'] = to
    message.set_content(text)
    message.add_alternative(html, subtype='html')
    try:
        with smtplib.SMTP(os.getenv('SMTP_HOST'), int(os.getenv('SMTP_PORT') or 587), timeout=20) as smtp:
            smtp.starttls()
            smtp.login(user, os.getenv('SMTP_PASSWORD'))
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(str(exc) or exc.__class__.__name__)
