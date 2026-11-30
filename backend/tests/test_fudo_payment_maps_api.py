"""Configuración de medios de pago de Fudo: solo con el permiso POSFudoMap y con historial."""
from datetime import date, datetime

import pytest

from app.extensions import db
from app.models import FudoPaymentMethodMap, FudoPaymentMethodMapEvent, Sale
from app.models.pos import CashRegister, PaymentMethod
from cash_helpers import make_methods, make_register
from pos_helpers import auth_headers, make_user, pos_app  # noqa: F401

URL = '/api/v1/pos/fudo-payment-maps'


@pytest.fixture
def ctx(pos_app):
    methods = make_methods()
    admin = make_user('admin@test.com', modules=('POSFudoMap',))
    return pos_app.test_client(), admin, methods


def test_cashier_without_module_forbidden(ctx):
    client, _admin, _methods = ctx
    cashier = make_user('caja@test.com', modules=('POS',))
    assert client.get(URL, headers=auth_headers(client, cashier)).status_code == 403
    response = client.put(URL, json={'fudo_name': 'Efectivo', 'payment_method_id': None},
                          headers=auth_headers(client, cashier))
    assert response.status_code == 403


def test_admin_sets_map_and_history(ctx):
    client, admin, methods = ctx
    headers = auth_headers(client, admin)
    response = client.put(URL, json={'fudo_name': 'Efectivo Pedidos Ya', 'payment_method_id': methods.efectivo.id},
                          headers=headers)
    assert response.status_code == 200
    assert FudoPaymentMethodMap.query.filter_by(fudo_name='Efectivo Pedidos Ya').one().payment_method_id \
        == methods.efectivo.id
    event = FudoPaymentMethodMapEvent.query.one()
    assert (event.fudo_name, event.old_value, event.new_value, event.user_id) == \
        ('Efectivo Pedidos Ya', None, methods.efectivo.id, admin.id)
    history = client.get(f'{URL}/history', headers=headers).get_json()['events']
    assert history[0]['fudo_name'] == 'Efectivo Pedidos Ya'
    assert history[0]['user'] == 'admin@test.com'


def test_unchanged_value_no_event(ctx):
    client, admin, methods = ctx
    headers = auth_headers(client, admin)
    body = {'fudo_name': 'Efectivo', 'payment_method_id': methods.efectivo.id}
    client.put(URL, json=body, headers=headers)
    client.put(URL, json=body, headers=headers)
    assert FudoPaymentMethodMapEvent.query.count() == 1


def test_unknown_payment_method_rejected(ctx):
    client, admin, _methods = ctx
    response = client.put(URL, json={'fudo_name': 'Efectivo', 'payment_method_id': 999},
                          headers=auth_headers(client, admin))
    assert response.status_code == 400


def test_seen_unmapped_names_listed(ctx):
    client, admin, _methods = ctx
    db.session.add(Sale(external_id=1, fecha=date(2026, 11, 29), creacion=datetime(2026, 11, 29, 15),
                        estado='Cerrada', total=100, source='fudo', medio_pago='Rappi'))
    db.session.commit()
    data = client.get(URL, headers=auth_headers(client, admin)).get_json()
    rappi = next(m for m in data['maps'] if m['fudo_name'] == 'Rappi')
    assert rappi['payment_method_id'] is None and rappi['configured'] is False
    assert {m['name'] for m in data['payment_methods']} >= {'Efectivo', 'Débito'}


def test_set_receiving_register(ctx):
    client, admin, _methods = ctx
    first, second = make_register('Caja 1'), make_register('Caja 2')
    first.receives_fudo = True
    db.session.commit()
    response = client.put(f'{URL}/register', json={'register_id': second.id}, headers=auth_headers(client, admin))
    assert response.status_code == 200
    assert db.session.get(CashRegister, first.id).receives_fudo is False
    assert db.session.get(CashRegister, second.id).receives_fudo is True
    event = FudoPaymentMethodMapEvent.query.one()
    assert (event.fudo_name, event.old_value, event.new_value) == ('__register__', first.id, second.id)
