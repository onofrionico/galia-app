"""La apertura con hora anterior toma las ventas de Fudo sin caja; las que quedan sin caja se listan."""
from datetime import timedelta

import pytest

from app.extensions import db
from app.models import Sale
from app.models.pos import CashEvent
from app.services.pos import cash_service
from app.services.pos.common import now
from app.services.sales_sync_service import apply_fudo_sales
from cash_helpers import make_register
from fudo_cash_helpers import fudo_payload
from pos_helpers import auth_headers, make_user, pos_app  # noqa: F401


@pytest.fixture
def user(pos_app):
    return make_user('caja@test.com', modules=('POS',))


def _import(sales):
    apply_fudo_sales(fudo_payload(sales))
    db.session.commit()


def test_backdated_open_takes_fudo_sales(user):
    start = now() - timedelta(hours=3)
    _import([(1, start + timedelta(minutes=5), [('Efectivo Pedidos Ya', 12500)], 'CLOSED')])
    assert Sale.query.filter_by(external_id=1).one().cash_session_id is None
    session = cash_service.open_session(user, make_register().id, 0, opened_at=start.isoformat() + '+00:00')
    assert Sale.query.filter_by(external_id=1).one().cash_session_id == session.id
    payload = CashEvent.query.filter_by(kind='opened').one().payload
    assert payload['fudo_taken'] == 1
    assert payload['fudo_total'] == '12500.00'


def test_backdated_open_skips_fudo_before_since(user):
    start = now() - timedelta(hours=3)
    _import([(1, start - timedelta(minutes=5), [('Efectivo', 1000)], 'CLOSED')])
    cash_service.open_session(user, make_register().id, 0, opened_at=start.isoformat() + '+00:00')
    assert Sale.query.filter_by(external_id=1).one().cash_session_id is None


def test_unassigned_lists_fudo_sales(pos_app, user):
    _import([(7, now() - timedelta(hours=1), [('Efectivo Pedidos Ya', 3000), ('Online Pedidos Ya', 500)], 'CLOSED')])
    client = pos_app.test_client()
    response = client.get('/api/v1/pos/cash/unassigned-payments', headers=auth_headers(client, user))
    assert response.status_code == 200
    rows = [r for r in response.get_json()['payments'] if r['source'] == 'fudo']
    assert {(r['method_name'], r['amount']) for r in rows} == {('Efectivo Pedidos Ya', 3000.0),
                                                              ('Online Pedidos Ya', 500.0)}
    assert all(r['sale_number'] == 7 for r in rows)
