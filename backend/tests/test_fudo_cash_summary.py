"""El arqueo suma las ventas de Fudo de la sesión según el mapeo de medios."""
from datetime import timedelta

import pytest

from app.extensions import db
from app.models import FudoPaymentMethodMap
from app.models.pos import PaymentMethod
from app.services.pos import cash_service, payment_service, sale_service
from app.services.pos.common import now
from app.services.sales_sync_service import apply_fudo_sales
from cash_helpers import make_register
from fudo_cash_helpers import fudo_payload
from pos_helpers import make_catalog, make_floor, make_user, pos_app  # noqa: F401


@pytest.fixture
def ctx(pos_app):
    user = make_user('caja@test.com', modules=('POS',))
    cat = make_catalog()
    mp = PaymentMethod(name='MercadoPago', kind='card', position=2)
    db.session.add(mp)
    db.session.add_all([FudoPaymentMethodMap(fudo_name='Efectivo Pedidos Ya', payment_method_id=cat.efectivo.id),
                        FudoPaymentMethodMap(fudo_name='Efectivo', payment_method_id=cat.efectivo.id),
                        FudoPaymentMethodMap(fudo_name='Mercado pago', payment_method_id=mp.id),
                        FudoPaymentMethodMap(fudo_name='Online Pedidos Ya', payment_method_id=None)])
    db.session.commit()
    session = cash_service.open_session(user, make_register().id, 7000)
    return user, cat, mp, session


def _import(sales):
    apply_fudo_sales(fudo_payload(sales))
    db.session.commit()


def _pos_cash_sale(user, cat):
    _salon, table, _t2 = make_floor()
    sale = sale_service.open_sale(user, 'salon', table_id=table.id, people=1)
    sale_service.add_item(user, sale.id, cat.unidad.id)  # $900
    sale_service.confirm_batch(user, sale.id)
    sale_service.request_bill(user, sale.id)
    payment_service.add_payment(user, sale.id, cat.efectivo.id, 900)


def _line(session, method_id):
    return next(line for line in cash_service.expected_lines(session) if line.method.id == method_id)


def test_fudo_cash_mapped_adds_to_expected_cash(ctx):
    user, cat, _mp, session = ctx
    _pos_cash_sale(user, cat)
    _import([(1, now() + timedelta(seconds=1), [('Efectivo Pedidos Ya', 12500)], 'CLOSED')])
    summary = cash_service.session_summary(session)
    assert summary['cash']['expected'] == 7000 + 900 + 12500
    assert summary['cash']['fudo'] == 12500.0
    assert _line(session, cat.efectivo.id).expected == 7000 + 900 + 12500


def test_fudo_online_is_informative(ctx):
    _user, cat, _mp, session = ctx
    _import([(1, now() + timedelta(seconds=1), [('Online Pedidos Ya', 61200)], 'CLOSED')])
    summary = cash_service.session_summary(session)
    assert summary['cash']['expected'] == 7000.0
    assert all(m['expected'] == (7000.0 if m['kind'] == 'cash' else 0.0) for m in summary['methods'])
    assert summary['fudo'] == [{'method_name': 'Online Pedidos Ya', 'count': 1, 'amount': 61200.0,
                                'payment_method_id': None, 'payment_method_name': None}]
    assert summary['fudo_total'] == 61200.0
    assert summary['turn_total'] == 61200.0


def test_fudo_mixed_split_by_method(ctx):
    _user, cat, mp, session = ctx
    _import([(1, now() + timedelta(seconds=1), [('Efectivo', 3000), ('Mercado pago', 2000)], 'CLOSED')])
    assert _line(session, cat.efectivo.id).expected == 7000 + 3000
    assert _line(session, mp.id).expected == 2000


def test_unmapped_method_listed(ctx):
    _user, _cat, _mp, session = ctx
    _import([(1, now() + timedelta(seconds=1), [('Rappi', 1500)], 'CLOSED')])
    summary = cash_service.session_summary(session)
    assert summary['fudo_unmapped'] == ['Rappi']
    assert summary['cash']['expected'] == 7000.0


def test_close_counts_include_fudo(ctx):
    user, cat, _mp, session = ctx
    _import([(1, now() + timedelta(seconds=1), [('Efectivo Pedidos Ya', 12500)], 'CLOSED')])
    closed = cash_service.close_session(user, session.id, [{'payment_method_id': cat.efectivo.id,
                                                            'counted': 19500}], '')
    cash_count = next(c for c in closed.counts if c.payment_method_id == cat.efectivo.id)
    assert cash_count.expected == 19500
    assert cash_count.difference == 0


def _closed_summary(user, cat, session):
    cash_service.close_session(user, session.id, [{'payment_method_id': m['payment_method_id'], 'counted': m['expected']}
                                                  for m in cash_service.session_summary(session)['methods']], '')
    return cash_service.session_summary(session)


def test_cancel_after_close_keeps_closed_summary(ctx):
    user, cat, _mp, session = ctx
    when = now() + timedelta(seconds=1)
    _import([(1, when, [('Efectivo Pedidos Ya', 12500)], 'CLOSED')])
    before = _closed_summary(user, cat, session)
    apply_fudo_sales(fudo_payload([(1, when, [('Efectivo Pedidos Ya', 12500)], 'CANCELED')]), True)
    db.session.commit()
    after = cash_service.session_summary(session)
    assert after['cash']['expected'] == before['cash']['expected'] == 19500.0
    assert after['fudo'] == before['fudo']


def test_remap_after_close_keeps_closed_summary(ctx):
    user, cat, mp, session = ctx
    _import([(1, now() + timedelta(seconds=1), [('Mercado pago', 2000)], 'CLOSED')])
    before = _closed_summary(user, cat, session)
    FudoPaymentMethodMap.query.filter_by(fudo_name='Mercado pago').one().payment_method_id = cat.efectivo.id
    db.session.commit()
    after = cash_service.session_summary(session)
    assert after['methods'] == before['methods']
    assert after['fudo'] == before['fudo']


def test_remap_while_open_applies(ctx):
    _user, cat, _mp, session = ctx
    _import([(1, now() + timedelta(seconds=1), [('Mercado pago', 2000)], 'CLOSED')])
    FudoPaymentMethodMap.query.filter_by(fudo_name='Mercado pago').one().payment_method_id = cat.efectivo.id
    db.session.commit()
    assert cash_service.session_summary(session)['cash']['expected'] == 9000.0
