"""Códigos públicos de reserva: no adivinables y fáciles de dictar (sin 0/O ni 1/I)."""
import secrets

ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def new_code():
    return 'MAG-' + ''.join(secrets.choice(ALPHABET) for _ in range(6))
