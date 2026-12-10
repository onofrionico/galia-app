"""Estado de facturación en el listado de Ventas y facturación sin imprimir (desde Ventas)."""
import pytest

from app.extensions import db
from app.models import Module
from app.models.pos import PaymentMethod, PrintJob
from app.services.fiscal import arca, invoice_service
from app.services.fiscal.arca.fake import FakeArca
from fiscal_helpers import closed_sale, configure_fiscal
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401
from print_helpers import make_printer


@pytest.fixture
def ctx(pos_app, monkeypatch):
    FakeArca.reset()
    monkeypatch.setattr(arca, 'get_gateway', lambda settings: FakeArca())
    if Module.query.filter_by(name='Sales').first() is None:
        db.session.add(Module(name='Sales', display_name='Ventas', is_active=True))
        db.session.commit()
    user = make_user('caja@test.com', modules=('POS', 'Anular', 'Sales'))
    cat = make_catalog()
    _salon, t1, t2 = make_floor()
    configure_fiscal()
    make_printer('Térmica caja', cashier=True)
    return pos_app.test_client(), user, cat, t1, t2


def test_billing_status_follows_invoices_and_credit_notes(ctx):
    _client, user, cat, t1, t2 = ctx
    sale = closed_sale(user, cat, t1)
    mixed = closed_sale(user, cat, t2, amount_cash=1000, amount_card=800)
    assert invoice_service.billing_status([sale.id])[sale.id] == {
        'status': 'not_invoiced', 'invoices': [], 'amount_left': '1800.00'}

    invoice = invoice_service.issue(user, sale.id, None)
    assert invoice_service.billing_status([sale.id])[sale.id]['status'] == 'invoiced'
    assert invoice_service.billing_status([sale.id])[sale.id]['invoices'] == [invoice.label]

    invoice_service.cancel(user, invoice.id)
    assert invoice_service.billing_status([sale.id])[sale.id]['status'] == 'not_invoiced'

    # El débito lo factura otro sistema: queda solo el efectivo, y facturado eso, la venta está completa.
    PaymentMethod.query.get(cat.debito.id).invoiced_externally = True
    db.session.commit()
    invoice_service.issue(user, mixed.id, None)
    assert invoice_service.billing_status([mixed.id])[mixed.id]['status'] == 'invoiced'


def test_billing_status_external_when_nothing_to_invoice(ctx):
    _client, user, cat, t1, _t2 = ctx
    PaymentMethod.query.get(cat.efectivo.id).invoiced_externally = True
    db.session.commit()
    sale = closed_sale(user, cat, t1)
    assert invoice_service.billing_status([sale.id])[sale.id]['status'] == 'external'


def test_issue_without_printing(ctx):
    _client, user, cat, t1, _t2 = ctx
    sale = closed_sale(user, cat, t1)
    invoice = invoice_service.issue(user, sale.id, None, print_ticket=False)
    assert invoice.status == 'authorized'
    assert PrintJob.query.filter_by(kind='invoice').count() == 0


def test_issue_endpoint_print_flag(ctx):
    client, user, cat, t1, t2 = ctx
    headers = auth_headers(client, user)
    silent = closed_sale(user, cat, t1)
    printed = closed_sale(user, cat, t2)
    assert client.post(f'/api/v1/fiscal/sales/{silent.id}/invoice', json={'print': False},
                       headers=headers).status_code == 201
    assert PrintJob.query.filter_by(kind='invoice').count() == 0
    assert client.post(f'/api/v1/fiscal/sales/{printed.id}/invoice', json={}, headers=headers).status_code == 201
    assert PrintJob.query.filter_by(kind='invoice').count() == 1


def test_sales_list_shows_billing_and_filters(ctx):
    client, user, cat, t1, t2 = ctx
    headers = auth_headers(client, user)
    invoiced = closed_sale(user, cat, t1)
    pending = closed_sale(user, cat, t2)
    invoice = invoice_service.issue(user, invoiced.id, None, print_ticket=False)

    rows = client.get('/api/v1/sales?fecha_desde=2000-01-01', headers=headers).get_json()['sales']
    by_pos = {row['pos_sale_id']: row for row in rows}
    assert by_pos[invoiced.id]['factura']['status'] == 'invoiced'
    assert by_pos[invoiced.id]['factura']['invoices'] == [invoice.label]
    assert by_pos[pending.id]['factura']['status'] == 'not_invoiced'

    without = client.get('/api/v1/sales?facturacion=sin_factura', headers=headers).get_json()['sales']
    assert [row['pos_sale_id'] for row in without] == [pending.id]
    with_invoice = client.get('/api/v1/sales?facturacion=con_factura', headers=headers).get_json()['sales']
    assert [row['pos_sale_id'] for row in with_invoice] == [invoiced.id]

    invoice_service.cancel(user, invoice.id)
    without = client.get('/api/v1/sales?facturacion=sin_factura', headers=headers).get_json()['sales']
    assert sorted(row['pos_sale_id'] for row in without) == sorted([pending.id, invoiced.id])
