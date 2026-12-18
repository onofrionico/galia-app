"""Razones sociales que facturan (emisores), sus credenciales de ARCA (clave cifrada con una clave derivada de
SECRET_KEY) y la derivación de cada medio de pago a una razón social."""
import base64
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from cryptography import x509
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.x509.oid import NameOID
from flask import current_app

from app.extensions import db
from app.models import Invoice, PaymentMethod
from app.models.fiscal import EMITTER_CONDITIONS, ENVIRONMENTS, FiscalSettings
from app.services.fiscal.receivers import valid_cuit
from app.services.pos.common import now
from app.services.pos.errors import PosError, bad_request, not_found
from app.utils.validation import clean_str

UNREADABLE = 'La clave del certificado no se puede leer: generá un certificado nuevo'
EXPIRY_WARNING = timedelta(days=30)
IVA_RATES = (Decimal('0'), Decimal('10.5'), Decimal('21'), Decimal('27'))


def _query(lock):
    query = FiscalSettings.query
    if lock:
        query = query.with_for_update().populate_existing()
    return query


def get_settings(lock=False):
    """La razón social predeterminada (None si todavía no hay ninguna)."""
    return _query(lock).filter_by(is_default=True).order_by(FiscalSettings.id).first()


def get_emitter(emitter_id, lock=False):
    try:
        emitter_id = int(emitter_id)
    except (TypeError, ValueError):
        raise bad_request('La razón social es inválida')
    emitter = _query(lock).filter_by(id=emitter_id).first()
    if emitter is None:
        raise not_found('La razón social no existe')
    return emitter


def list_emitters():
    """Predeterminada primero, después las activas y al final las desactivadas."""
    return FiscalSettings.query.order_by(FiscalSettings.is_default.desc(), FiscalSettings.is_active.desc(),
                                         FiscalSettings.id).all()


def _new_emitter():
    emitter = FiscalSettings(iva_condition='monotributo', environment='homologacion', default_iva_rate=21,
                             is_active=True, limit_warning_pct=80, updated_at=now())
    emitter.is_default = FiscalSettings.query.filter_by(is_default=True).first() is None
    db.session.add(emitter)
    return emitter


def get_or_create_settings():
    """La predeterminada; si no hay ninguna razón social, crea la primera (queda predeterminada)."""
    settings = get_settings()
    if settings is None:
        settings = _new_emitter()
        db.session.flush()
    return settings


def create_emitter(data):
    """Razón social nueva con los datos de `data`. La primera queda predeterminada. No hace commit."""
    emitter = _new_emitter()
    db.session.flush()
    return update_settings(data, emitter)


def set_default(emitter):
    if not emitter.is_active:
        raise bad_request('Activá la razón social antes de hacerla predeterminada')
    for other in FiscalSettings.query.filter(FiscalSettings.is_default.is_(True), FiscalSettings.id != emitter.id):
        other.is_default = False
    db.session.flush()
    emitter.is_default = True
    emitter.updated_at = now()
    return emitter


def delete_emitter(emitter):
    """Solo se borra una razón social sin comprobantes; con comprobantes, se desactiva. No hace commit."""
    if emitter.is_default:
        raise bad_request('No se puede borrar la razón social predeterminada: elegí otra antes')
    if Invoice.query.filter_by(emitter_id=emitter.id).first() is not None:
        raise bad_request('La razón social tiene comprobantes: desactivala en lugar de borrarla')
    PaymentMethod.query.filter_by(fiscal_emitter_id=emitter.id).update({'fiscal_emitter_id': None})
    from app.models import ArcaToken
    ArcaToken.query.filter_by(emitter_id=emitter.id).delete()
    db.session.delete(emitter)


def external_method_ids():
    """Medios cuyos pagos Galia no factura: los que factura otro sistema y el de gift card (la gift card se
    factura al venderla, así que consumirla no se vuelve a facturar)."""
    return {m.id for m in PaymentMethod.query.filter(
        db.or_(PaymentMethod.invoiced_externally.is_(True), PaymentMethod.is_gift_card.is_(True)))}


def resolve_emitter(method, emitters, default):
    """Razón social que factura un medio de pago: la derivada si está activa, si no la predeterminada."""
    target = emitters.get(method.fiscal_emitter_id) if method is not None else None
    return target if target is not None and target.is_active else default


def routing():
    methods = PaymentMethod.query.order_by(PaymentMethod.position, PaymentMethod.id).all()
    default = get_settings()
    return {'default_emitter_id': default.id if default else None,
            'methods': [{'id': m.id, 'name': m.name, 'kind': m.kind, 'is_active': m.is_active,
                         'invoiced_externally': m.invoiced_externally, 'emitter_id': m.fiscal_emitter_id}
                        for m in methods]}


def update_routing(data):
    """`data`: {'methods': {id_medio: id_razon_social | None}}. None = la predeterminada. No hace commit."""
    entries = data.get('methods') if isinstance(data, dict) else None
    if not isinstance(entries, dict):
        raise bad_request('Indicá la razón social de cada medio de pago')
    for method_id, emitter_id in entries.items():
        try:
            method = db.session.get(PaymentMethod, int(method_id))
        except (TypeError, ValueError):
            method = None
        if method is None:
            raise not_found('El medio de pago no existe')
        if emitter_id in (None, ''):
            method.fiscal_emitter_id = None
            continue
        emitter = get_emitter(emitter_id)
        if not emitter.is_active:
            raise bad_request(f'{emitter.display_name} está desactivada')
        method.fiscal_emitter_id = emitter.id
    return routing()


def _fernet():
    secret = current_app.config['SECRET_KEY'].encode()
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b'galia-fiscal-key').derive(secret)
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_key(pem):
    return _fernet().encrypt(pem.encode()).decode()


def decrypt_key(token):
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError, AttributeError):
        raise PosError(UNREADABLE)


def _check_environment(environment):
    if environment not in ENVIRONMENTS:
        raise bad_request('El entorno tiene que ser homologación o producción')


def generate_csr(settings, environment):
    """Clave RSA 2048 nueva y pedido de certificado para subir a ARCA. Borra el certificado anterior del entorno."""
    _check_environment(environment)
    if not settings.cuit or not settings.business_name:
        raise bad_request('Completá el CUIT y la razón social antes de generar el pedido')
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, 'AR'),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, settings.business_name[:64]),
                         x509.NameAttribute(NameOID.COMMON_NAME, 'galia'),
                         x509.NameAttribute(NameOID.SERIAL_NUMBER, f'CUIT {settings.cuit}')])
    csr = x509.CertificateSigningRequestBuilder().subject_name(subject).sign(key, hashes.SHA256())
    key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
    csr_pem = csr.public_bytes(serialization.Encoding.PEM).decode()
    settings.set_credential(environment, 'private_key', encrypt_key(key_pem))
    settings.set_credential(environment, 'csr', csr_pem)
    settings.set_credential(environment, 'certificate', None)
    settings.set_credential(environment, 'cert_expires_at', None)
    settings.updated_at = now()
    return csr_pem


def save_certificate(settings, environment, pem):
    """Valida que el certificado sea PEM, corresponda a la clave del entorno y no esté vencido."""
    _check_environment(environment)
    try:
        cert = x509.load_pem_x509_certificate((pem or '').strip().encode())
    except ValueError:
        raise bad_request('Eso no es un certificado válido: pegá el contenido completo, con BEGIN y END')
    encrypted = settings.credential(environment, 'private_key')
    if not encrypted:
        raise bad_request('Primero generá el pedido de certificado (CSR)')
    key = serialization.load_pem_private_key(decrypt_key(encrypted).encode(), password=None)
    if cert.public_key().public_numbers() != key.public_key().public_numbers():
        raise bad_request('El certificado no corresponde a la clave de Galia: subí el CSR que generó Galia')
    expires = cert.not_valid_after
    if expires <= datetime.utcnow():
        raise bad_request(f'El certificado venció el {expires:%d/%m/%Y}')
    settings.set_credential(environment, 'certificate', cert.public_bytes(serialization.Encoding.PEM).decode())
    settings.set_credential(environment, 'cert_expires_at', expires)
    settings.updated_at = now()
    return expires


def _credential_problem(settings):
    environment = settings.environment
    if not settings.credential(environment, 'private_key') or not settings.credential(environment, 'certificate'):
        return f'certificado de {"homologación" if environment == "homologacion" else "producción"}'
    expires = settings.credential(environment, 'cert_expires_at')
    if expires and expires <= datetime.utcnow():
        return f'el certificado venció el {expires:%d/%m/%Y}: generá uno nuevo'
    try:
        decrypt_key(settings.credential(environment, 'private_key'))
    except PosError:
        return 'la clave del certificado no se puede leer: generá un certificado nuevo'
    return None


def missing(settings):
    if settings is None:
        return ['CUIT y datos del emisor', 'punto de venta', 'certificado']
    items = []
    if not settings.cuit or not settings.business_name or not settings.address or not settings.activity_start:
        items.append('CUIT y datos del emisor')
    if not settings.point_of_sale:
        items.append('punto de venta')
    problem = _credential_problem(settings)
    if problem:
        items.append(problem)
    return items


def require_ready(settings):
    items = missing(settings)
    if items:
        raise PosError(f'Falta configurar la facturación: {", ".join(items)}')


def active_credentials(settings):
    environment = settings.environment
    cert = settings.credential(environment, 'certificate')
    encrypted = settings.credential(environment, 'private_key')
    if not cert or not encrypted:
        raise PosError('Falta configurar la facturación: certificado')
    return cert, decrypt_key(encrypted)


def settings_to_dict(settings):
    def creds(environment):
        expires = settings.credential(environment, 'cert_expires_at')
        return {'has_key': bool(settings.credential(environment, 'private_key')),
                'has_csr': bool(settings.credential(environment, 'csr')),
                'has_certificate': bool(settings.credential(environment, 'certificate')),
                'expires_at': expires.isoformat() if expires else None,
                'expires_soon': bool(expires and expires - datetime.utcnow() < EXPIRY_WARNING)}

    return {
        'id': settings.id, 'alias': settings.alias, 'display_name': settings.display_name,
        'is_default': settings.is_default, 'is_active': settings.is_active,
        'annual_limit': f'{settings.annual_limit:.2f}' if settings.annual_limit is not None else None,
        'limit_warning_pct': settings.limit_warning_pct,
        'cuit': settings.cuit, 'business_name': settings.business_name, 'address': settings.address,
        'gross_income': settings.gross_income,
        'activity_start': settings.activity_start.isoformat() if settings.activity_start else None,
        'iva_condition': settings.iva_condition, 'point_of_sale': settings.point_of_sale,
        'environment': settings.environment,
        'cf_id_threshold': f'{settings.cf_id_threshold:.2f}' if settings.cf_id_threshold is not None else None,
        'default_iva_rate': f'{Decimal(settings.default_iva_rate):.2f}',
        'consumer_legend': settings.consumer_legend,
        'credentials': {env: creds(env) for env in ENVIRONMENTS},
        'missing': missing(settings),
    }


def _decimal(value, label):
    if value in (None, ''):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise bad_request(f'{label} es inválido')
    if not number.is_finite() or number < 0:
        raise bad_request(f'{label} es inválido')
    return number


def update_settings(data, settings=None):
    """Datos del emisor, punto de venta, entorno, umbral de identificación, alícuota y límite anual.
    Sin `settings`, la predeterminada. No hace commit."""
    settings = settings or get_or_create_settings()
    if 'alias' in data:
        settings.alias = clean_str(data['alias'], 60)
    if 'cuit' in data:
        cuit = ''.join(ch for ch in str(data['cuit'] or '') if ch.isdigit())
        if not valid_cuit(cuit):
            raise bad_request('El CUIT es inválido')
        settings.cuit = cuit
    for field, limit in (('business_name', 120), ('address', 200), ('gross_income', 40), ('consumer_legend', 300)):
        if field in data:
            setattr(settings, field, clean_str(data[field], limit))
    if 'activity_start' in data:
        try:
            settings.activity_start = date.fromisoformat(data['activity_start']) if data['activity_start'] else None
        except (TypeError, ValueError):
            raise bad_request('La fecha de inicio de actividades es inválida')
    if 'iva_condition' in data:
        if data['iva_condition'] not in EMITTER_CONDITIONS:
            raise bad_request('La condición frente al IVA es inválida')
        settings.iva_condition = data['iva_condition']
    if 'point_of_sale' in data:
        value = data['point_of_sale']
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 99999:
            raise bad_request('El punto de venta tiene que ser un número entre 1 y 99999')
        settings.point_of_sale = value
    if 'environment' in data:
        _check_environment(data['environment'])
        settings.environment = data['environment']
    if 'cf_id_threshold' in data:
        settings.cf_id_threshold = _decimal(data['cf_id_threshold'], 'El umbral de identificación')
    if 'default_iva_rate' in data:
        rate = _decimal(data['default_iva_rate'], 'La alícuota de IVA')
        if rate not in IVA_RATES:
            raise bad_request('La alícuota tiene que ser 0, 10,5, 21 o 27')
        settings.default_iva_rate = rate
    if 'annual_limit' in data:
        settings.annual_limit = _decimal(data['annual_limit'], 'El límite anual')
        settings.limit_alert_level = None  # con otro límite, los avisos vuelven a empezar
    if 'limit_warning_pct' in data:
        pct = data['limit_warning_pct']
        if isinstance(pct, bool) or not isinstance(pct, int) or not 1 <= pct <= 100:
            raise bad_request('El aviso tiene que ser un porcentaje entre 1 y 100')
        settings.limit_warning_pct = pct
        settings.limit_alert_level = None
    if 'is_active' in data:
        if not isinstance(data['is_active'], bool):
            raise bad_request('El estado de la razón social es inválido')
        if not data['is_active'] and settings.is_default:
            raise bad_request('No se puede desactivar la razón social predeterminada: elegí otra antes')
        settings.is_active = data['is_active']
    if ('cuit' in data or 'point_of_sale' in data) and settings.cuit and settings.point_of_sale:
        # Dos razones sociales con el mismo CUIT y punto de venta se pisarían la numeración en ARCA.
        twin = FiscalSettings.query.filter(FiscalSettings.cuit == settings.cuit, FiscalSettings.id != settings.id,
                                           FiscalSettings.point_of_sale == settings.point_of_sale).first()
        if twin is not None:
            raise bad_request(f'{twin.display_name} ya usa ese CUIT con el mismo punto de venta')
    settings.updated_at = now()
    return settings
