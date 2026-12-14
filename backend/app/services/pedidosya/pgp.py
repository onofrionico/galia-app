"""Clave PGP para recibir la credencial de PedidosYa sin instalar nada.

PedidosYa pide una clave pública PGP y manda la credencial de agregador cifrada con ella. Generamos el par acá,
guardamos la privada cifrada (con la clave derivada de SECRET_KEY) y desciframos el mensaje en el backend: la
privada nunca se muestra ni se descarga.
"""
import json
import re
import warnings

from app.services.pedidosya import settings as py_settings
from app.services.pos.common import now

with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    import pgpy
    from pgpy.constants import (CompressionAlgorithm, HashAlgorithm, KeyFlags, PubKeyAlgorithm,
                                SymmetricKeyAlgorithm)

KEY_BITS = 4096
KEY_NAME = 'Galia Café'


class PgpError(ValueError):
    pass


def generate(settings, email=None):
    """Crea un par de claves nuevo en `settings`. No hace commit. Devuelve la pública (armored)."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        key = pgpy.PGPKey.new(PubKeyAlgorithm.RSAEncryptOrSign, KEY_BITS)
        uid = pgpy.PGPUID.new(KEY_NAME, comment='PedidosYa', email=email or '')
        key.add_uid(uid, usage={KeyFlags.Sign, KeyFlags.EncryptCommunications, KeyFlags.EncryptStorage},
                    hashes=[HashAlgorithm.SHA256, HashAlgorithm.SHA512],
                    ciphers=[SymmetricKeyAlgorithm.AES256, SymmetricKeyAlgorithm.AES128],
                    compression=[CompressionAlgorithm.ZLIB, CompressionAlgorithm.Uncompressed])
    settings.pgp_public_key = str(key.pubkey)
    settings.pgp_private_key = py_settings.encrypt(str(key))
    settings.pgp_created_at = now()
    return settings.pgp_public_key


def _private_key(settings):
    armored = py_settings.decrypt(settings.pgp_private_key) if settings and settings.pgp_private_key else None
    if not armored:
        raise PgpError('Primero generá la clave PGP')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        key, _ = pgpy.PGPKey.from_blob(armored)
    return key


def decrypt(settings, armored_message):
    """Descifra el mensaje que mandó PedidosYa (texto con -----BEGIN PGP MESSAGE-----)."""
    text = (armored_message or '').strip()
    if '-----BEGIN PGP MESSAGE-----' not in text:
        raise PgpError('Pegá el mensaje completo, desde -----BEGIN PGP MESSAGE----- hasta -----END PGP MESSAGE-----')
    key = _private_key(settings)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            message = pgpy.PGPMessage.from_blob(text)
            plain = key.decrypt(message).message
    except Exception:
        raise PgpError('No se pudo descifrar: ¿lo cifraron con la clave que generaste acá?')
    if isinstance(plain, (bytes, bytearray)):
        plain = plain.decode('utf-8', errors='replace')
    return str(plain)


_USER = re.compile(r'(?:user(?:name)?|usuario|client[_ ]?id)\s*[:=]\s*(\S+)', re.I)
_PASS = re.compile(r'(?:pass(?:word)?|contrase(?:ñ|n)a|secret|client[_ ]?secret)\s*[:=]\s*(\S+)', re.I)


def find_credential(text):
    """Busca usuario y contraseña en el texto descifrado (JSON o líneas "clave: valor"). None si no los encuentra."""
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict):
        lowered = {str(k).lower(): v for k, v in data.items()}
        user = lowered.get('username') or lowered.get('user') or lowered.get('client_id')
        password = lowered.get('password') or lowered.get('secret') or lowered.get('client_secret')
        if user and password:
            return str(user), str(password)
    user, password = _USER.search(text), _PASS.search(text)
    if user and password:
        return user.group(1).strip('"\','), password.group(1).strip('"\',')
    return None
