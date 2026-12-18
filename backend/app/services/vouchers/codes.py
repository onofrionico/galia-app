"""Códigos de voucher y de gift card: 10 caracteres sin letras confusas, mostrados como GAL-XXXXX-XXXXX
(vouchers) o GIFT-XXXXX-XXXXX (gift cards)."""
import re
import secrets

ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'  # sin 0, O, 1, I, L
CODE_LENGTH = 10
PREFIX = 'GAL'


def generate_code():
    return ''.join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(raw, prefix=PREFIX):
    """Mayúsculas y solo alfanuméricos; quita el prefijo (GAL, o el de las gift cards) si viene tipeado completo."""
    cleaned = re.sub(r'[^A-Z0-9]', '', (raw or '').upper())
    if len(cleaned) == CODE_LENGTH + len(prefix) and cleaned.startswith(prefix):
        cleaned = cleaned[len(prefix):]
    return cleaned


def format_code(code, prefix=PREFIX):
    return f'{prefix}-{code[:5]}-{code[5:]}'
