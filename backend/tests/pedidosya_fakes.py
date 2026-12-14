"""Avisos falsos del middleware de PedidosYa: los tests nunca salen a PedidosYa."""
import jwt

from app.extensions import db
from app.models import PaymentMethod, PedidosYaProductMap
from app.services.pedidosya import settings as py_settings
from app.services.pos.common import now

SECRET = 'py-secret'
REMOTE_ID = 'galia-cafe'


def signed(secret=SECRET, service='middleware'):
    token = jwt.encode({'service': service}, secret, algorithm='HS512')
    return {'Authorization': f'Bearer {token}'}


def configure(user, enabled=True):
    online = PaymentMethod(name='PedidosYa online', kind='other', position=10)
    cash = PaymentMethod.query.filter_by(name='Efectivo').first() or PaymentMethod(name='Efectivo', kind='cash')
    db.session.add_all([online, cash])
    db.session.flush()
    settings = py_settings.get_or_create_settings()
    settings.remote_id = REMOTE_ID
    settings.webhook_secret = py_settings.encrypt(SECRET)
    settings.operator_user_id = user.id
    settings.online_payment_method_id = online.id
    settings.cash_payment_method_id = cash.id
    settings.enabled = enabled
    db.session.commit()
    return settings


def map_product(code, variant):
    db.session.add(PedidosYaProductMap(pedidosya_code=code, product_variant_id=variant.id, updated_at=now()))
    db.session.commit()


def order_payload(token='tok-1', code='A1B2', products=None, paid=True, discounts=None, test=False):
    return {
        'token': token,
        'code': code,
        'createdAt': '2026-12-14T17:00:00.000Z',
        'expeditionType': 'delivery',
        'test': test,
        'customer': {'firstName': 'Ana', 'lastName': 'Pérez'},
        'comments': {'customerComment': 'Sin azúcar'},
        'payment': {'type': 'online' if paid else 'cash', 'status': 'paid' if paid else 'pending'},
        'price': {'grandTotal': '0', 'subTotal': '0'},
        'discounts': discounts or [],
        'products': products if products is not None else [
            {'remoteCode': 'CORT', 'name': 'Cortado', 'quantity': 2, 'unitPrice': '2500.00', 'paidPrice': '5000.00',
             'selectedToppings': [{'name': 'Canela', 'price': '200.00', 'quantity': 1}]},
            {'remoteCode': 'MED', 'name': 'Medialuna', 'quantity': 3, 'unitPrice': '1000', 'paidPrice': '3000'},
        ],
    }
