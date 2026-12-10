"""Filtro por medio de pago en el listado de Ventas: incluye las ventas mixtas que usaron ese medio."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Module, Sale, SalePayment
from fiscal_helpers import closed_sale, configure_fiscal
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401


@pytest.fixture
def ctx(pos_app):
    if Module.query.filter_by(name='Sales').first() is None:
        db.session.add(Module(name='Sales', display_name='Ventas', is_active=True))
        db.session.commit()
    user = make_user('caja@test.com', modules=('POS', 'Sales'))
    cat = make_catalog()
    _salon, t1, t2 = make_floor()
    configure_fiscal()
    return pos_app.test_client(), user, cat, t1, t2


def _fudo_sale(medio, payments):
    sale = Sale(source='fudo', fecha=date(2026, 12, 1), estado='Cerrada', total=Decimal('1000'), creacion=datetime(2026, 12, 1, 12),
                medio_pago=medio, origen='Fudo')
    sale.payments = [SalePayment(method_name=name, amount=Decimal(amount)) for name, amount in payments]
    db.session.add(sale)
    db.session.commit()
    return sale


def _ids(client, headers, medio):
    rows = client.get('/api/v1/sales', query_string={'medio_pago': medio}, headers=headers).get_json()['sales']
    return sorted(row['id'] for row in rows)


def test_filter_by_payment_method_includes_mixed_sales(ctx):
    client, user, cat, t1, t2 = ctx
    headers = auth_headers(client, user)
    cash = closed_sale(user, cat, t1)
    mixed = closed_sale(user, cat, t2, amount_cash=1000, amount_card=800)
    fudo_card = _fudo_sale('Tarjeta de crédito', [('Tarjeta de crédito', '1000')])
    fudo_mixed = _fudo_sale('Mixto', [('Efectivo', '400'), ('Tarjeta de crédito', '600')])
    manual = Sale(source='manual', fecha=date(2026, 12, 1), creacion=datetime(2026, 12, 1, 12), estado='Cerrada', total=Decimal('500'),
                  medio_pago='Efectivo')
    db.session.add(manual)
    db.session.commit()

    by_pos = {row['pos_sale_id']: row['id']
              for row in client.get('/api/v1/sales', headers=headers).get_json()['sales'] if row['pos_sale_id']}
    cash_row, mixed_row = by_pos[cash.id], by_pos[mixed.id]

    assert _ids(client, headers, cat.efectivo.name) == sorted([cash_row, mixed_row, fudo_mixed.id, manual.id])
    assert _ids(client, headers, cat.debito.name) == [mixed_row]
    assert _ids(client, headers, 'Tarjeta de crédito') == sorted([fudo_card.id, fudo_mixed.id])
    assert _ids(client, headers, 'Mixto') == sorted([mixed_row, fudo_mixed.id])
    assert _ids(client, headers, 'Cheque') == []


def test_filter_options_list_each_payment_method_and_mixto_last(ctx):
    client, user, cat, t1, t2 = ctx
    headers = auth_headers(client, user)
    closed_sale(user, cat, t2, amount_cash=1000, amount_card=800)
    _fudo_sale('Mixto', [('Transferencia', '400'), ('Tarjeta de crédito', '600')])

    medios = client.get('/api/v1/sales/filters', headers=headers).get_json()['medios_pago']
    assert medios[-1] == 'Mixto'
    assert set(medios) == {cat.efectivo.name, cat.debito.name, 'Transferencia', 'Tarjeta de crédito', 'Mixto'}
