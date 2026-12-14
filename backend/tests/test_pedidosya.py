from decimal import Decimal

import pytest

from app.extensions import db
from app.models import PedidosYaEvent, Sale
from app.models.pos import PosSale
from pedidosya_fakes import REMOTE_ID, configure, map_product, order_payload, signed
from pos_helpers import auth_headers, make_catalog, make_user, pos_app  # noqa: F401

ORDER_URL = f'/api/v1/pedidosya/plugin/order/{REMOTE_ID}'


def status_url(token):
    return f'/api/v1/pedidosya/plugin/remoteId/{REMOTE_ID}/remoteOrder/{token}/posOrderStatus'


@pytest.fixture
def ctx(pos_app):
    client = pos_app.test_client()
    operator = make_user('pedidosya@test.com', modules=('POS',))
    cat = make_catalog()
    settings = configure(operator)
    map_product('CORT', cat.taza)
    map_product('MED', cat.unidad)
    return client, cat, settings


def _sale(token='tok-1'):
    return PosSale.query.filter_by(channel='pedidosya', external_id=token).one()


def test_order_creates_closed_delivery_sale_paid_online(ctx):
    client, cat, settings = ctx
    response = client.post(ORDER_URL, json=order_payload(), headers=signed())
    assert response.status_code == 200
    assert response.get_json() == {'remoteResponse': {'remoteOrderId': 'tok-1'}}
    sale = _sale()
    assert sale.sale_type == 'delivery' and sale.status == 'closed'
    assert sale.customer_name == 'Ana Pérez'
    assert sale.comment == 'PedidosYa #A1B2 · Sin azúcar'
    assert sale.total == Decimal('8400.00')
    assert [p.method_name for p in sale.payments] == ['PedidosYa online']
    cortado = sale.items[0]
    assert cortado.product_variant_id == cat.taza.id and cortado.unit_price == Decimal('2500.00')
    assert cortado.modifiers_total == Decimal('200.00') and cortado.note == 'Con: Canela'
    assert all(i.status == 'confirmed' for i in sale.items)
    # Descuenta stock como cualquier tanda confirmada.
    db.session.refresh(cat.unidad)
    assert cat.unidad.stock_quantity == Decimal('2')
    # Se proyecta como delivery de PedidosYa para los reportes.
    row = db.session.get(Sale, sale.sale_id)
    assert row.tipo_venta == 'Delivery' and row.origen == 'PedidosYa' and row.total == Decimal('8400.00')
    event = PedidosYaEvent.query.one()
    assert event.sale_id == sale.id and event.processed_at is not None and event.error is None


def test_cash_order_uses_cash_method(ctx):
    client, _cat, _settings = ctx
    client.post(ORDER_URL, json=order_payload(paid=False), headers=signed())
    assert [p.method_name for p in _sale().payments] == ['Efectivo']


def test_same_order_twice_creates_one_sale(ctx):
    client, _cat, _settings = ctx
    client.post(ORDER_URL, json=order_payload(), headers=signed())
    again = client.post(ORDER_URL, json=order_payload(), headers=signed())
    assert again.status_code == 200
    assert PosSale.query.filter_by(channel='pedidosya').count() == 1


def test_unmapped_product_enters_with_its_name(ctx):
    client, _cat, _settings = ctx
    products = [{'remoteCode': 'TOST', 'name': 'Tostado', 'quantity': 1, 'unitPrice': '4000'}]
    response = client.post(ORDER_URL, json=order_payload(products=products), headers=signed())
    assert response.status_code == 200
    item = _sale().items[0]
    assert item.product_name == 'Tostado' and item.note == 'Sin mapear: Tostado'
    assert _sale().total == Decimal('4000.00')


def test_vendor_discount_lowers_total(ctx):
    client, _cat, _settings = ctx
    client.post(ORDER_URL, json=order_payload(discounts=[{'name': '10% off', 'amount': '400'}]), headers=signed())
    sale = _sale()
    assert sale.total == Decimal('8000.00') and sale.payments[0].amount == Decimal('8000.00')


def test_bad_signature_is_rejected(ctx):
    client, _cat, _settings = ctx
    assert client.post(ORDER_URL, json=order_payload(), headers=signed(secret='otro')).status_code == 401
    assert client.post(ORDER_URL, json=order_payload(), headers=signed(service='otro')).status_code == 401
    assert client.post(ORDER_URL, json=order_payload()).status_code == 401
    assert PosSale.query.count() == 0


def test_unknown_remote_id_is_rejected(ctx):
    client, _cat, _settings = ctx
    response = client.post('/api/v1/pedidosya/plugin/order/otro-local', json=order_payload(), headers=signed())
    assert response.status_code == 404


def test_disabled_integration_keeps_the_event_without_sale(ctx):
    client, _cat, settings = ctx
    settings.enabled = False
    db.session.commit()
    response = client.post(ORDER_URL, json=order_payload(), headers=signed())
    assert response.status_code == 503
    assert PosSale.query.count() == 0
    assert PedidosYaEvent.query.one().error == 'La integración está apagada'


def test_invalid_order_is_logged(ctx):
    client, _cat, _settings = ctx
    response = client.post(ORDER_URL, json=order_payload(products=[]), headers=signed())
    assert response.status_code == 400
    assert PedidosYaEvent.query.one().error == 'El pedido no tiene productos'


def test_test_orders_do_not_enter_the_pos(ctx):
    client, _cat, _settings = ctx
    assert client.post(ORDER_URL, json=order_payload(test=True), headers=signed()).status_code == 200
    assert PosSale.query.count() == 0


def test_cancellation_voids_payments_and_sale(ctx):
    client, cat, _settings = ctx
    client.post(ORDER_URL, json=order_payload(), headers=signed())
    response = client.put(status_url('tok-1'), json={'status': 'ORDER_CANCELLED', 'message': 'Cliente'},
                          headers=signed())
    assert response.status_code == 200
    sale = _sale()
    assert sale.status == 'cancelled' and sale.cancel_reason == 'Cancelado por PedidosYa: Cliente'
    assert all(p.cancelled_at is not None for p in sale.payments)
    assert sale.sale_id is None and Sale.query.count() == 0
    db.session.refresh(cat.unidad)
    assert cat.unidad.stock_quantity == Decimal('5')
    # Una segunda cancelación no hace nada.
    assert client.put(status_url('tok-1'), json={'status': 'ORDER_CANCELLED'}, headers=signed()).status_code == 200


def test_cancellation_before_the_order_applies_when_it_arrives(ctx):
    client, _cat, _settings = ctx
    assert client.put(status_url('tok-1'), json={'status': 'ORDER_CANCELLED'}, headers=signed()).status_code == 200
    client.post(ORDER_URL, json=order_payload(), headers=signed())
    assert _sale().status == 'cancelled'


def test_missing_configuration_answers_503(pos_app):
    client = pos_app.test_client()
    operator = make_user('pedidosya@test.com')
    make_catalog()
    settings = configure(operator)
    settings.cash_payment_method_id = None
    db.session.commit()
    response = client.post(ORDER_URL, json=order_payload(paid=False), headers=signed())
    assert response.status_code == 503
    assert 'medio de pago efectivo' in PedidosYaEvent.query.one().error


def test_admin_settings_and_product_maps(ctx):
    client, cat, _settings = ctx
    admin = make_user('admin@test.com', role='admin')
    headers = auth_headers(client, admin)
    data = client.get('/api/v1/pedidosya/settings', headers=headers).get_json()
    assert data['enabled'] is True and data['has_webhook_secret'] is True and data['missing'] == []
    assert 'webhook_secret' not in data
    saved = client.put('/api/v1/pedidosya/settings', json={'middleware_username': 'galia', 'middleware_password': 'x'},
                       headers=headers).get_json()
    assert saved['middleware_username'] == 'galia' and saved['has_middleware_password'] is True
    off = client.put('/api/v1/pedidosya/settings', json={'enabled': True, 'cash_payment_method_id': None},
                     headers=headers)
    assert off.status_code == 400
    put = client.put('/api/v1/pedidosya/product-maps',
                     json={'pedidosya_code': 'TOST', 'pedidosya_name': 'Tostado', 'product_variant_id': cat.unidad.id},
                     headers=headers)
    assert put.status_code == 200 and put.get_json()['product_name'] == 'Medialuna'
    assert len(client.get('/api/v1/pedidosya/product-maps', headers=headers).get_json()) == 3
    assert client.get('/api/v1/pedidosya/events', headers=headers).status_code == 200


def test_settings_are_admin_only(ctx):
    client, _cat, _settings = ctx
    employee = make_user('caja@test.com', modules=('POS',))
    headers = auth_headers(client, employee)
    assert client.get('/api/v1/pedidosya/settings', headers=headers).status_code == 403


def test_pgp_key_and_credential(ctx):
    import pgpy
    client, _cat, _settings = ctx
    admin = make_user('admin@test.com', role='admin')
    headers = auth_headers(client, admin)
    created = client.post('/api/v1/pedidosya/pgp-key', json={}, headers=headers)
    assert created.status_code == 200
    public = created.get_json()['pgp_public_key']
    assert public.startswith('-----BEGIN PGP PUBLIC KEY BLOCK-----')
    assert 'PRIVATE' not in str(created.get_json())
    # No pisa la clave sin confirmar.
    assert client.post('/api/v1/pedidosya/pgp-key', json={}, headers=headers).status_code == 409
    # PedidosYa cifra la credencial con nuestra pública.
    key, _ = pgpy.PGPKey.from_blob(public)
    message = str(key.encrypt(pgpy.PGPMessage.new('username: galia-agg\npassword: s3cr3t')))
    response = client.post('/api/v1/pedidosya/credential', json={'message': message}, headers=headers)
    body = response.get_json()
    assert response.status_code == 200 and body['saved'] is True
    assert body['settings']['middleware_username'] == 'galia-agg' and body['settings']['has_middleware_password']
    bad = client.post('/api/v1/pedidosya/credential', json={'message': 'hola'}, headers=headers)
    assert bad.status_code == 400


def test_find_credential_formats():
    from app.services.pedidosya.pgp import find_credential
    assert find_credential('{"username": "u", "password": "p"}') == ('u', 'p')
    assert find_credential('Usuario: u1\nContraseña: p1') == ('u1', 'p1')
    assert find_credential('hola') is None
