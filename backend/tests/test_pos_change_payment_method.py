"""Cambiar el medio de un pago de una venta cerrada del POS sin reabrirla."""
import pytest

from app.extensions import db
from app.models import Sale
from app.models.pos import PaymentMethod, PosPayment
from app.services.pos import cash_service, payment_service, sale_service
from app.services.pos.errors import PosError
from cash_helpers import make_register
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401


@pytest.fixture
def ctx(pos_app):
    user = make_user('caja@test.com', modules=('POS', 'Anular'))
    cat = make_catalog()
    mp = PaymentMethod(name='MercadoPago', kind='other', position=4)
    gift = PaymentMethod(name='Gift card', kind='other', position=100, is_gift_card=True)
    db.session.add_all([mp, gift])
    db.session.commit()
    _salon, t1, t2 = make_floor()
    return user, cat, mp, gift, (t1, t2)


def _closed(user, cat, table, method_id):
    sale = sale_service.open_sale(user, 'salon', table_id=table.id, people=1)
    sale_service.add_item(user, sale.id, cat.unidad.id)  # $900
    sale_service.confirm_batch(user, sale.id)
    sale_service.request_bill(user, sale.id)
    sale = payment_service.add_payment(user, sale.id, method_id, 900)
    assert sale.status == 'closed'
    return sale


def test_change_keeps_sale_closed_and_updates_the_report_row(ctx):
    user, cat, mp, _g, (t1, _t2) = ctx
    session = cash_service.open_session(user, make_register().id, 0)
    sale = _closed(user, cat, t1, mp.id)
    row_id = sale.sale_id
    assert db.session.get(Sale, row_id).medio_pago == 'MercadoPago'

    sale = payment_service.change_payment_method(user, sale.payments[0].id, cat.efectivo.id)

    assert sale.status == 'closed' and sale.paid_total == 900 and sale.sale_id == row_id
    old, new = sorted(sale.payments, key=lambda p: p.id)
    assert old.cancelled_at is not None and old.cancel_reason == 'Cambio de medio de pago'
    assert new.cancelled_at is None and new.method_name == 'Efectivo' and new.amount == 900
    assert new.cash_session_id == session.id and old.cancel_cash_session_id == session.id
    assert db.session.get(Sale, row_id).medio_pago == 'Efectivo'
    by_name = {m['method_name']: m for m in cash_service.session_summary(session)['methods']}
    assert by_name['Efectivo']['expected'] == 900.0
    assert by_name.get('MercadoPago', {'expected': 0.0})['expected'] == 0.0


def test_mixed_sale_reports_mixto_until_both_payments_match(ctx):
    user, cat, mp, _g, (t1, _t2) = ctx
    sale = sale_service.open_sale(user, 'salon', table_id=t1.id, people=1)
    sale_service.add_item(user, sale.id, cat.unidad.id)
    sale_service.confirm_batch(user, sale.id)
    sale_service.request_bill(user, sale.id)
    payment_service.add_payment(user, sale.id, cat.efectivo.id, 400)
    sale = payment_service.add_payment(user, sale.id, mp.id, 500)
    assert db.session.get(Sale, sale.sale_id).medio_pago == 'Mixto'
    mp_payment = next(p for p in sale.payments if p.method_name == 'MercadoPago')
    sale = payment_service.change_payment_method(user, mp_payment.id, cat.efectivo.id)
    assert db.session.get(Sale, sale.sale_id).medio_pago == 'Efectivo'


def test_rejections(ctx):
    user, cat, mp, gift, (t1, t2) = ctx
    sale = _closed(user, cat, t1, mp.id)
    payment_id = sale.payments[0].id
    with pytest.raises(PosError, match='ya está con ese medio'):
        payment_service.change_payment_method(user, payment_id, mp.id)
    db.session.rollback()
    with pytest.raises(PosError, match='gift card'):
        payment_service.change_payment_method(user, payment_id, gift.id)
    db.session.rollback()
    with pytest.raises(PosError, match='Mercado Pago'):
        payment = db.session.get(PosPayment, payment_id)
        payment.mp_payment_id = '123'
        db.session.commit()
        payment_service.change_payment_method(user, payment_id, cat.efectivo.id)
    db.session.rollback()

    billing = sale_service.open_sale(user, 'salon', table_id=t2.id, people=1)
    sale_service.add_item(user, billing.id, cat.unidad.id)
    sale_service.confirm_batch(user, billing.id)
    sale_service.request_bill(user, billing.id)
    billing = payment_service.add_payment(user, billing.id, cat.efectivo.id, 100)
    with pytest.raises(PosError, match='venta cerrada'):
        payment_service.change_payment_method(user, billing.payments[0].id, mp.id)


def test_api_requires_anular(ctx, pos_app):
    user, cat, mp, _g, (t1, _t2) = ctx
    sale = _closed(user, cat, t1, mp.id)
    client = pos_app.test_client()
    payment_id = sale.payments[0].id
    cashier = make_user('cobra@test.com', modules=('POS', 'Cobrar'))
    denied = client.post(f'/api/v1/pos/payments/{payment_id}/method', json={'payment_method_id': cat.efectivo.id},
                         headers=auth_headers(client, cashier))
    assert denied.status_code == 403
    ok = client.post(f'/api/v1/pos/payments/{payment_id}/method', json={'payment_method_id': cat.efectivo.id},
                     headers=auth_headers(client, user))
    assert ok.status_code == 200
    body = ok.get_json()
    assert body['status'] == 'closed'
    assert [p['method_name'] for p in body['payments'] if p['is_active']] == ['Efectivo']
