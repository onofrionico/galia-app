"""Resultado económico de las campañas de vouchers: gasto de los tickets y costo real."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models.expense import Expense, ExpenseCategory
from app.models.sale import Sale
from app.services.vouchers import batches, economics, redeem
from app.services.vouchers.codes import format_code
from app.utils.timezone_utils import get_current_date_argentina
from voucher_helpers import auth_headers, make_batch, make_catalog, make_user, open_sale, pos_app  # noqa: F401


def _last_month_day():
    return get_current_date_argentina().replace(day=1) - timedelta(days=5)


def _set_rate(sales='10000', direct='3000', indirect='5000'):
    """Ventas y gastos del mes pasado: 30 % de costo de mercadería por defecto."""
    day = _last_month_day()
    directo = ExpenseCategory(name='Mercadería', expense_type='directo')
    indirecto = ExpenseCategory(name='Alquiler', expense_type='indirecto')
    db.session.add_all([directo, indirecto])
    db.session.flush()
    db.session.add_all([
        Sale(fecha=day, creacion=datetime(day.year, day.month, day.day, 12), estado='Cerrada', total=Decimal(sales)),
        Sale(fecha=day, creacion=datetime(day.year, day.month, day.day, 13), estado='Cancelada', total=Decimal('99999')),
        Expense(fecha=day, importe=Decimal(direct), category_id=directo.id),
        Expense(fecha=day, importe=Decimal('50000'), category_id=directo.id, cancelado=True),
        Expense(fecha=day, importe=Decimal(indirect), category_id=indirecto.id),
    ])
    db.session.commit()


def _redeem_and_close(cashier, sale, voucher, people=None):
    redeem.redeem_voucher(cashier, sale.id, format_code(voucher.code))
    sale.status = 'closed'
    sale.people = people
    db.session.commit()


def _setup():
    cashier = make_user('caja@test.com', modules=('POS', 'Cobrar'))
    return cashier, make_catalog()


def test_cost_rate_uses_direct_expenses_over_closed_sales_of_last_three_months(pos_app):
    _set_rate()
    info = economics.cost_rate()
    assert info['rate'] == Decimal('0.3')
    today = get_current_date_argentina()
    assert info['to'] == today.replace(day=1) - timedelta(days=1)
    assert info['from'].day == 1 and info['from'] < info['to']


def test_cost_rate_is_none_without_sales(pos_app):
    assert economics.cost_rate()['rate'] is None


def test_batch_economics_compares_ticket_against_voucher(pos_app):
    _set_rate()
    cashier, catalog = _setup()
    batch = make_batch(amount='1000', quantity=2)
    sale = open_sale(cashier, catalog, quantity=3)  # 2.700
    _redeem_and_close(cashier, sale, batch.vouchers[0], people=2)

    detail = batches.batch_detail(batch.id)
    eco = detail['economics']
    assert eco['redeemed'] == 1 and eco['tickets'] == 1 and eco['people'] == 2
    assert eco['ticket_subtotal'] == 2700 and eco['paid_by_customers'] == 1700
    assert eco['cost_rate'] == 30.0
    assert eco['merchandise_cost'] == 810 and eco['real_cost'] == -890  # dejó plata
    assert eco['break_even_ticket'] == pytest.approx(1428.57)
    redeemed = [v for v in detail['vouchers'] if v['status'] == 'redeemed'][0]
    assert redeemed['sale_subtotal'] == 2700 and redeemed['sale_paid'] == 1700
    free = [v for v in detail['vouchers'] if v['status'] == 'available'][0]
    assert free['sale_subtotal'] is None
    assert batches.list_batches()[0]['real_cost'] == -890


def test_voucher_covering_whole_ticket_costs_its_merchandise(pos_app):
    _set_rate()
    cashier, catalog = _setup()
    batch = make_batch(amount='5000', quantity=1)
    sale = open_sale(cashier, catalog, quantity=2)  # 1.800, el resto del voucher se pierde
    _redeem_and_close(cashier, sale, batch.vouchers[0])
    eco = batches.batch_detail(batch.id)['economics']
    assert eco['paid_by_customers'] == 0 and eco['discount_total'] == 1800
    assert eco['real_cost'] == 540 and eco['people'] is None


def test_sale_with_two_vouchers_splits_ticket(pos_app):
    _set_rate()
    cashier, catalog = _setup()
    first = make_batch(amount='1000', quantity=1, name='Sorteo A')
    second = make_batch(amount='1000', quantity=1, name='Sorteo B')
    sale = open_sale(cashier, catalog, quantity=3)  # 2.700 − 2.000 = 700
    redeem.redeem_voucher(cashier, sale.id, format_code(first.vouchers[0].code))
    _redeem_and_close(cashier, sale, second.vouchers[0])
    eco = batches.batch_detail(first.id)['economics']
    assert eco['ticket_subtotal'] == 1350 and eco['paid_by_customers'] == 350
    assert eco['real_cost'] == 55


def test_open_or_practice_sales_do_not_count(pos_app):
    _set_rate()
    cashier, catalog = _setup()
    batch = make_batch(amount='1000', quantity=2)
    open_sale_ = open_sale(cashier, catalog, quantity=3)
    redeem.redeem_voucher(cashier, open_sale_.id, format_code(batch.vouchers[0].code))  # en uso, no canjeado
    eco = batches.batch_detail(batch.id)['economics']
    assert eco['redeemed'] == 0 and eco['real_cost'] == 0 and eco['average_ticket'] is None


def test_without_rate_real_cost_is_unknown(pos_app):
    cashier, catalog = _setup()
    batch = make_batch(amount='1000', quantity=1)
    sale = open_sale(cashier, catalog, quantity=3)
    _redeem_and_close(cashier, sale, batch.vouchers[0])
    eco = batches.batch_detail(batch.id)['economics']
    assert eco['ticket_subtotal'] == 2700
    assert eco['real_cost'] is None and eco['merchandise_cost'] is None and eco['break_even_ticket'] is None


def test_report_endpoint_groups_by_campaign_in_period(pos_app):
    _set_rate()
    cashier, catalog = _setup()
    batch = make_batch(amount='1000', quantity=2)
    make_batch(amount='2000', quantity=1, name='Sin canjes')
    sale = open_sale(cashier, catalog, quantity=3)
    _redeem_and_close(cashier, sale, batch.vouchers[0])
    client = pos_app.test_client()
    headers = auth_headers(client, make_user('admin@test.com', role='admin'))
    day = sale.business_date.isoformat()
    body = client.get(f'/api/v1/reports/vouchers?start_date={day}&end_date={day}', headers=headers).get_json()
    assert [c['name'] for c in body['campaigns']] == ['Sorteo Instagram']
    assert body['campaigns'][0]['real_cost'] == -890 and body['campaigns'][0]['issued'] == 2
    assert body['totals']['real_cost'] == -890
    before = (sale.business_date - timedelta(days=1)).isoformat()
    empty = client.get(f'/api/v1/reports/vouchers?start_date={before}&end_date={before}', headers=headers).get_json()
    assert empty['campaigns'] == [] and empty['totals']['redeemed'] == 0


def test_report_endpoint_requires_reports_module(pos_app):
    client = pos_app.test_client()
    headers = auth_headers(client, make_user('caja@test.com', modules=('POS',)))
    assert client.get('/api/v1/reports/vouchers', headers=headers).status_code == 403
