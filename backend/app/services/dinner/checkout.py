"""Preferencias de Mercado Pago Checkout Pro para la seña de una reserva."""
import os

import pytz

from app.services.mercadopago import get_client
from app.services.mercadopago.settings import get_settings
from app.utils.timezone_utils import ARGENTINA_TZ


def carta_url():
    return os.getenv('CARTA_SITE_URL', 'http://localhost:5174').rstrip('/')


def backend_url():
    return os.getenv('BACKEND_PUBLIC_URL', 'http://localhost:5000').rstrip('/')


def client():
    return get_client(get_settings())


def _argentina_iso(moment_utc):
    return pytz.utc.localize(moment_utc).astimezone(ARGENTINA_TZ).isoformat(timespec='milliseconds')


def preference_body(reservation, event):
    back = f'{carta_url()}/{event.slug}?reserva={reservation.code}'
    return {
        'items': [{'id': reservation.code, 'title': f'Seña {event.name} — {reservation.guests_count} comensales',
                   'quantity': 1, 'unit_price': float(reservation.deposit), 'currency_id': 'ARS'}],
        'external_reference': reservation.code,
        'payer': {'name': reservation.name, **({'email': reservation.email} if reservation.email else {})},
        'back_urls': {'success': back, 'pending': back, 'failure': back},
        'auto_return': 'approved',
        'notification_url': f'{backend_url()}/api/public/dinner/mp-notify',
        'statement_descriptor': 'GALIA CAFE',
        'expires': True,
        'expiration_date_to': _argentina_iso(reservation.hold_expires_at),
    }


def create_preference(reservation, event):
    """(id de preferencia, init_point) de la seña de `reservation`."""
    preference = client().create_preference(preference_body(reservation, event), f'dinner-{reservation.code}')
    return preference['id'], preference['init_point']
