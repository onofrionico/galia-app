"""Medio de pago al cargar o editar una venta a mano en Ventas: se elige de la lista de medios del POS."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Module, PaymentMethod, Sale
from pos_helpers import auth_headers, make_catalog, make_user, pos_app  # noqa: F401


@pytest.fixture
def ctx(pos_app):
    if Module.query.filter_by(name='Sales').first() is None:
        db.session.add(Module(name='Sales', display_name='Ventas', is_active=True))
        db.session.commit()
    user = make_user('ventas@test.com', modules=('Sales',))
    make_catalog()  # Efectivo y Débito
    db.session.add_all([
        PaymentMethod(name='MercadoPago', kind='other', position=4),
        PaymentMethod(name='Cheque', kind='other', position=5, is_active=False),
        PaymentMethod(name='Gift card', kind='other', position=100, is_gift_card=True),
    ])
    db.session.commit()
    client = pos_app.test_client()
    return client, auth_headers(client, user)


def _new_sale(client, headers, medio):
    return client.post('/api/v1/sales', headers=headers,
                       json={'fecha': '2026-12-20', 'total': 1000, 'medio_pago': medio})


def test_options_are_active_pos_methods_without_gift_card_and_mixto_last(ctx):
    client, headers = ctx
    medios = client.get('/api/v1/sales/payment-methods', headers=headers).get_json()['medios_pago']
    assert medios == ['Efectivo', 'Débito', 'MercadoPago', 'Mixto']


def test_create_accepts_a_listed_method_or_empty(ctx):
    client, headers = ctx
    assert _new_sale(client, headers, 'MercadoPago').get_json()['medio_pago'] == 'MercadoPago'
    assert _new_sale(client, headers, 'Mixto').get_json()['medio_pago'] == 'Mixto'
    assert _new_sale(client, headers, '').get_json()['medio_pago'] is None
    assert _new_sale(client, headers, None).get_json()['medio_pago'] is None


@pytest.mark.parametrize('medio', ['mercado pago', 'Cheque', 'Gift card', 'Lo que sea'])
def test_create_rejects_methods_outside_the_list(ctx, medio):
    client, headers = ctx
    resp = _new_sale(client, headers, medio)
    assert resp.status_code == 400
    assert resp.get_json()['error'] == 'Elegí un medio de pago de la lista'
    assert Sale.query.count() == 0


def test_edit_keeps_an_old_free_text_value_but_cannot_type_a_new_one(ctx):
    client, headers = ctx
    old = Sale(source='fudo', fecha=date(2026, 11, 20), creacion=datetime(2026, 11, 20, 12), estado='Cerrada',
               total=Decimal('500'), medio_pago='Getnetsantander')
    db.session.add(old)
    db.session.commit()
    url = f'/api/v1/sales/{old.id}'

    resp = client.put(url, headers=headers, json={'medio_pago': 'Getnetsantander', 'comentario': 'ok'})
    assert resp.status_code == 200
    assert resp.get_json()['medio_pago'] == 'Getnetsantander'

    resp = client.put(url, headers=headers, json={'medio_pago': 'Getnet'})
    assert resp.status_code == 400
    assert db.session.get(Sale, old.id).medio_pago == 'Getnetsantander'

    resp = client.put(url, headers=headers, json={'medio_pago': 'Efectivo'})
    assert resp.status_code == 200
    assert resp.get_json()['medio_pago'] == 'Efectivo'
