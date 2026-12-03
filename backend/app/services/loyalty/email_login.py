"""Entrar a "Mis cafecitos" sin Google: mandamos un código de 6 dígitos al mail y el cliente lo escribe.

Sin contraseñas: tener acceso al mail alcanza para probar que la cuenta es suya. Solo guardamos el hash del
código, vence a los 15 minutos y admite pocos intentos.
"""
import hashlib
import hmac
import logging
import re
import secrets
from datetime import date, datetime, timedelta

from flask import current_app, render_template
from sqlalchemy import func

from app.extensions import db
from app.models.loyalty import REFERRAL_SOURCES, Customer, CustomerLoginCode
from app.services import mailer
from app.services.loyalty.errors import LoyaltyError

logger = logging.getLogger(__name__)

CODE_MINUTES = 15
MAX_ATTEMPTS = 5
MAX_CODES_PER_WINDOW = 3
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def normalize_email(raw):
    email = (raw or '').strip().lower() if isinstance(raw, str) else ''
    if not email or len(email) > 255 or not EMAIL_RE.match(email):
        raise LoyaltyError('Escribí un mail válido')
    return email


def _hash(code):
    key = current_app.config['SECRET_KEY'].encode()
    return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()


def find_customer(email):
    """El cliente con ese mail, venga de Google o de un registro con mail. Si hubiera duplicados, el más viejo."""
    return Customer.query.filter(func.lower(Customer.email) == email).order_by(Customer.id).first()


def send_code(raw_email):
    email = normalize_email(raw_email)
    now = datetime.utcnow()
    recent = CustomerLoginCode.query.filter(CustomerLoginCode.email == email,
                                            CustomerLoginCode.created_at > now - timedelta(minutes=CODE_MINUTES)).count()
    if recent >= MAX_CODES_PER_WINDOW:
        raise LoyaltyError('Ya te mandamos varios códigos. Revisá tu correo (y el spam) o probá en unos minutos.', 429)
    code = f'{secrets.randbelow(10 ** 6):06d}'
    row = CustomerLoginCode(email=email, code_hash=_hash(code), expires_at=now + timedelta(minutes=CODE_MINUTES))
    db.session.add(row)
    db.session.commit()
    context = {'code': code, 'minutes': CODE_MINUTES}
    try:
        mailer.send_mail(email, f'Tu código para Mis cafecitos: {code}',
                         render_template('loyalty/login_code.html', **context),
                         render_template('loyalty/login_code.txt', **context))
    except mailer.MailError as exc:
        logger.warning('No se pudo mandar el código de Mis cafecitos: %s', exc)
        db.session.delete(row)
        db.session.commit()
        raise LoyaltyError('No pudimos mandarte el mail. Probá de nuevo en un rato.', 503)
    return email


def check_code(raw_email, raw_code):
    """Devuelve el código válido (sin marcarlo usado: eso pasa cuando el cliente efectivamente entra)."""
    email = normalize_email(raw_email)
    code = (raw_code or '').strip() if isinstance(raw_code, str) else ''
    row = (CustomerLoginCode.query.filter(CustomerLoginCode.email == email, CustomerLoginCode.used_at.is_(None))
           .order_by(CustomerLoginCode.id.desc()).first())
    if row is None or row.expires_at < datetime.utcnow() or row.attempts >= MAX_ATTEMPTS:
        raise LoyaltyError('El código venció o ya no sirve. Pedí uno nuevo.', 401)
    if not hmac.compare_digest(row.code_hash, _hash(code)):
        row.attempts += 1
        db.session.commit()
        raise LoyaltyError('El código no es correcto', 401)
    return email, row


def mark_used(row):
    row.used_at = datetime.utcnow()


def parse_profile(body, require_name=False):
    """Datos que el cliente completa al registrarse (o después, en su perfil). Solo devuelve lo que vino."""
    profile = {}
    for key, label in (('first_name', 'nombre'), ('last_name', 'apellido')):
        if key in body:
            value = (body.get(key) or '').strip()[:100] if isinstance(body.get(key), str) else ''
            if require_name and not value:
                raise LoyaltyError(f'Falta tu {label}')
            profile[key] = value or None
        elif require_name:
            raise LoyaltyError(f'Falta tu {label}')
    if 'phone' in body:
        phone = (body.get('phone') or '').strip()[:30] if isinstance(body.get('phone'), str) else ''
        profile['phone'] = phone or None
    if 'birth_date' in body:
        profile['birth_date'] = _birth_date(body.get('birth_date'))
    if 'referral_source' in body:
        source = body.get('referral_source') or None
        if source is not None and source not in REFERRAL_SOURCES:
            raise LoyaltyError('Opción inválida en "¿Cómo nos conociste?"')
        profile['referral_source'] = source
    return profile


def _birth_date(raw):
    if raw in (None, ''):
        return None
    try:
        value = date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise LoyaltyError('Fecha de cumpleaños inválida')
    if value.year < 1900 or value > date.today():
        raise LoyaltyError('Fecha de cumpleaños inválida')
    return value
