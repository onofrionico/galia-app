"""Configuración de PedidosYa y verificación de los avisos que manda su middleware."""
import base64

import jwt
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from flask import current_app

from app.extensions import db
from app.models import PaymentMethod, PedidosYaSettings, User
from app.models.pedidosya import SETTINGS_ID


def get_settings():
    return PedidosYaSettings.query.filter_by(id=SETTINGS_ID).first()


def get_or_create_settings():
    settings = get_settings()
    if settings is None:
        settings = PedidosYaSettings(id=SETTINGS_ID, enabled=False)
        db.session.add(settings)
        db.session.flush()
    return settings


def _fernet():
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b'galia-pedidosya-secret').derive(
        current_app.config['SECRET_KEY'].encode())
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text):
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token):
    """Descifra un valor guardado con `encrypt`. None si no se puede leer (por ejemplo, cambió SECRET_KEY)."""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError, AttributeError):
        return None


def webhook_secret(settings):
    if settings is None or not settings.webhook_secret:
        return None
    return decrypt(settings.webhook_secret)


def verify_request(settings, authorization):
    """El middleware firma cada aviso con un JWT (HS512) con el secreto compartido y el claim service=middleware."""
    secret = webhook_secret(settings)
    if not secret or not authorization:
        return False
    token = authorization.split(' ', 1)[1].strip() if authorization.lower().startswith('bearer ') else ''
    if not token:
        return False
    try:
        claims = jwt.decode(token, secret, algorithms=['HS512'])
    except jwt.PyJWTError:
        return False
    return claims.get('service') == 'middleware'


def missing(settings):
    """Lo que falta configurar para que un pedido pueda entrar al POS."""
    if settings is None:
        return ['código del local', 'secreto', 'usuario', 'medio de pago online', 'medio de pago efectivo']
    items = []
    if not settings.remote_id:
        items.append('código del local')
    if not webhook_secret(settings):
        items.append('secreto')
    user = db.session.get(User, settings.operator_user_id) if settings.operator_user_id else None
    if user is None or not user.is_active:
        items.append('usuario')
    for label, method_id in (('medio de pago online', settings.online_payment_method_id),
                             ('medio de pago efectivo', settings.cash_payment_method_id)):
        method = db.session.get(PaymentMethod, method_id) if method_id else None
        if method is None or not method.is_active:
            items.append(label)
    return items


def _operator_email(settings):
    user = db.session.get(User, settings.operator_user_id) if settings.operator_user_id else None
    return user.email if user else None


def to_dict(settings):
    settings = settings or PedidosYaSettings(enabled=False)
    return {
        'enabled': bool(settings.enabled),
        'remote_id': settings.remote_id,
        'has_webhook_secret': bool(settings.webhook_secret),
        'middleware_username': settings.middleware_username,
        'has_middleware_password': bool(settings.middleware_password),
        'operator_user_id': settings.operator_user_id,
        'operator_email': _operator_email(settings),
        'pgp_public_key': settings.pgp_public_key,
        'pgp_created_at': settings.pgp_created_at.isoformat() if settings.pgp_created_at else None,
        'online_payment_method_id': settings.online_payment_method_id,
        'cash_payment_method_id': settings.cash_payment_method_id,
        'missing': missing(settings if settings.id else None),
    }
