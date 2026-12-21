from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from flask import current_app

from app.extensions import db
from app.models import Product, ProductCategory, ProductVariant, Sale
from app.routes.reports import get_sales_metrics
from app.services.dinner import admin, event_cash, pos_deposit, reservations
from app.services.mercadopago.fake import FakeMercadoPago
from app.services.pos import cash_service, payment_service, sale_service
from app.utils.timezone_utils import business_date
from cash_helpers import make_register
from dinner_helpers import (auth_headers, fake_mp, make_catalog, make_event, make_user, pos_app,  # noqa: F401
                            slot, guests_payload)


@pytest.fixture
def setup(fake_mp):
    user = make_user('caja@test.com', modules=('POS', 'Eventos'))
    catalog = make_catalog()
    cash_service.open_session(user, make_register().id, 0)
    today = business_date(datetime.utcnow())
    event = make_event(menu_price='1000', pairing_price='0', event_date=today)
    category = ProductCategory(name='Eventos')
    db.session.add(category)
    db.session.flush()
    product = Product(name='Cena Magnolia', category_id=category.id)
    db.session.add(product)
    db.session.flush()
    menu = ProductVariant(product_id=product.id, name='Menú adulto', price=Decimal('1000'), stock_quantity=0, min_stock=0)
    db.session.add(menu)
    db.session.commit()
    body = {'name': 'Sofía Romero', 'email': 'sofia@mail.com', 'phone': '1155551234',
            'slot_id': slot(event, '21:00').id, 'guests': guests_payload(event, 2)}
    reservation = reservations.create('magnolia', body)
    reservations.apply_payment(FakeMercadoPago.pay_preference(reservation.mp_preference_id))
    return user, catalog, event, product, menu, reservation, today


def _close(user, catalog, variant_id, quantity, reservation=None):
    sale = sale_service.open_sale(user, 'counter')
    sale_service.add_item(user, sale.id, variant_id, quantity=quantity)
    sale_service.confirm_batch(user, sale.id)
    if reservation is not None:
        sale = pos_deposit.apply(user, sale.id, reservation.id)
    else:
        sale_service.request_bill(user, sale.id)
        db.session.refresh(sale)
    payment_service.add_payment(user, sale.id, catalog.efectivo.id, sale.balance, tendered=sale.balance)
    db.session.refresh(sale)
    assert sale.status == 'closed'
    return sale


def _row(sale):
    return db.session.get(Sale, sale.sale_id)


def test_sale_with_applied_deposit_goes_to_the_event(setup):
    user, catalog, event, _p, menu, reservation, today = setup
    dinner = _close(user, catalog, menu.id, 2, reservation)
    cafe = _close(user, catalog, catalog.unidad.id, 1)
    assert _row(dinner).dinner_event_id == event.id
    assert _row(cafe).dinner_event_id is None
    # Los reportes mensuales solo cuentan la venta del café.
    assert get_sales_metrics(today, today) == {'total': 900.0, 'count': 1, 'ticket_promedio': 900.0}


def test_sale_with_event_product_goes_to_the_event_once_the_product_is_set(setup):
    user, catalog, event, product, menu, _r, _today = setup
    walk_in = _close(user, catalog, menu.id, 1)  # reserva cargada a mano, sin seña
    assert _row(walk_in).dinner_event_id is None
    event_cash.set_product(event, product.id)
    db.session.commit()
    assert _row(walk_in).dinner_event_id == event.id
    later = _close(user, catalog, menu.id, 1)
    assert _row(later).dinner_event_id == event.id
    event_cash.set_product(event, None)
    db.session.commit()
    assert _row(walk_in).dinner_event_id is None


def test_sale_on_another_day_is_not_the_event(setup):
    user, catalog, event, product, menu, _r, _today = setup
    event.event_date = date(2020, 1, 1)
    event.product_id = product.id
    db.session.commit()
    sale = _close(user, catalog, menu.id, 1)
    assert _row(sale).dinner_event_id is None


def test_table_opened_after_midnight_is_still_the_event(setup):
    """El día comercial corta a las 6: una mesa abierta a la 1:30 es de la cena de la noche anterior."""
    user, catalog, event, product, menu, _r, today = setup
    next_day = today + timedelta(days=1)
    late = _close(user, catalog, menu.id, 1)
    late.opened_at = datetime.combine(next_day, time(4, 30))  # 1:30 en Argentina
    late.business_date = next_day  # el día calendario ya cambió
    morning = _close(user, catalog, menu.id, 1)
    morning.opened_at = datetime.combine(next_day, time(10, 0))  # 7:00 en Argentina: ya es otro día
    morning.business_date = next_day
    db.session.commit()
    event_cash.set_product(event, product.id)
    db.session.commit()
    assert _row(late).dinner_event_id == event.id
    assert _row(morning).dinner_event_id is None
    assert event_cash.summary(event)['sales']['count'] == 1


def test_summary(setup):
    user, catalog, event, product, menu, reservation, _today = setup
    event_cash.set_product(event, product.id)
    db.session.commit()
    _close(user, catalog, menu.id, 2, reservation)  # 2000: 1000 de seña y 1000 en efectivo
    _close(user, catalog, menu.id, 1)  # sin seña: 1000 en efectivo
    _close(user, catalog, catalog.unidad.id, 1)  # del café: no cuenta
    data = event_cash.summary(event)
    assert data['product_id'] == product.id
    assert data['sales'] == {'count': 2, 'people': 0, 'total': 3000.0}
    assert data['collected'] == [{'method': 'Efectivo', 'amount': 2000.0}]
    assert data['deposits_in_sales'] == 1000.0
    assert data['deposits']['paid'] == {'count': 1, 'amount': 1000.0}
    assert data['deposits']['applied'] == {'count': 1, 'amount': 1000.0}
    assert data['deposits']['not_applied']['count'] == 0
    assert data['total'] == 3000.0


def test_summary_counts_deposits_outside_the_pos(setup):
    user, _c, event, _p, _m, reservation, _today = setup
    other = reservations.create('magnolia', {'name': 'Leo', 'email': 'l@mail.com', 'phone': '1155550000',
                                             'slot_id': slot(event, '22:00').id, 'guests': guests_payload(event, 1)})
    reservations.apply_payment(FakeMercadoPago.pay_preference(other.mp_preference_id))
    admin.cancel(user, other.id, 'No puede venir', False)
    data = event_cash.summary(event)
    assert data['deposits']['not_applied'] == {'count': 1, 'amount': float(reservation.paid_amount)}
    assert data['deposits']['kept'] == {'count': 1, 'amount': float(other.paid_amount)}
    assert data['total'] == float(reservation.paid_amount + other.paid_amount)


def test_api(setup):
    user, _c, event, product, _m, _r, _today = setup
    client = current_app.test_client()
    headers = auth_headers(client, user)
    response = client.put(f'/api/v1/dinner/events/{event.slug}', json={'product_id': product.id}, headers=headers)
    assert response.status_code == 200 and response.get_json()['product_id'] == product.id
    data = client.get(f'/api/v1/dinner/events/{event.slug}/cash', headers=headers).get_json()
    assert data['product_id'] == product.id
    assert {'id': product.id, 'name': 'Cena Magnolia'} in data['products']
    bad = client.put(f'/api/v1/dinner/events/{event.slug}', json={'product_id': 99999}, headers=headers)
    assert bad.status_code == 400
    other = auth_headers(client, make_user('mozo@test.com'))
    assert client.get(f'/api/v1/dinner/events/{event.slug}/cash', headers=other).status_code == 403
