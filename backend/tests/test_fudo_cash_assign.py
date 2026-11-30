"""Pagos de las ventas de Fudo y su asignación a la caja abierta al importarlas."""
from datetime import timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Sale
from app.services.pos import fudo_cash
from app.services.pos.common import now
from app.services.sale_fudo_parsing import index_included, parse_fudo_payments
from app.services.sales_sync_service import apply_fudo_sales
from cash_helpers import make_register
from fudo_cash_helpers import fudo_payload, make_session
from pos_helpers import make_user, pos_app  # noqa: F401


@pytest.fixture
def ctx(pos_app):
    return make_user('caja@test.com', modules=('POS',)), make_register()


def _import(sales, update_existing=False):
    result = apply_fudo_sales(fudo_payload(sales), update_existing)
    db.session.commit()
    return result


def _sale(external_id):
    return Sale.query.filter_by(external_id=external_id).one()


def test_new_fudo_sale_assigned_to_open_session(ctx):
    user, register = ctx
    session = make_session(user, register)
    _import([(1, now() - timedelta(minutes=30), [('Efectivo Pedidos Ya', 12500)], 'CLOSED')])
    sale = _sale(1)
    assert sale.cash_session_id == session.id
    assert len(sale.payments) == 1
    assert sale.payments[0].amount == Decimal('12500')


def test_sale_closed_before_opening_stays_unassigned(ctx):
    user, register = ctx
    make_session(user, register, opened_at=now() - timedelta(hours=1))
    _import([(1, now() - timedelta(hours=2), [('Efectivo', 1000)], 'CLOSED')])
    assert _sale(1).cash_session_id is None


def test_late_sale_after_close_stays_unassigned(ctx):
    user, register = ctx
    close = now() - timedelta(minutes=10)
    make_session(user, register, opened_at=close - timedelta(hours=8), closed_at=close)
    _import([(1, close - timedelta(minutes=5), [('Efectivo Pedidos Ya', 1000)], 'CLOSED')])
    assert _sale(1).cash_session_id is None


def test_skipped_existing_sale_gets_linked(ctx):
    user, register = ctx
    when = now() - timedelta(minutes=30)
    _import([(1, when, [('Efectivo', 1000)], 'CLOSED')])
    sale = _sale(1)
    sale.payments.clear()
    db.session.commit()
    session = make_session(user, register, opened_at=when - timedelta(hours=1))
    _import([(1, when, [('Efectivo', 1000)], 'CLOSED')], update_existing=False)
    sale = _sale(1)
    assert sale.cash_session_id == session.id
    assert len(sale.payments) == 1


def test_cancelled_in_fudo_removed_from_open_session(ctx):
    user, register = ctx
    make_session(user, register)
    when = now() - timedelta(minutes=30)
    _import([(1, when, [('Efectivo', 1000)], 'CLOSED')])
    _import([(1, when, [('Efectivo', 1000)], 'CANCELED')], update_existing=True)
    sale = _sale(1)
    assert sale.estado == 'Cancelada'
    assert sale.cash_session_id is None


def test_sale_in_closed_session_untouched(ctx):
    user, register = ctx
    session = make_session(user, register)
    when = now() - timedelta(minutes=30)
    _import([(1, when, [('Efectivo', 1000)], 'CLOSED')])
    session.status, session.closed_at = 'closed', now()
    db.session.commit()
    _import([(1, when, [('Efectivo', 400), ('Mercado pago', 600)], 'CANCELED')], update_existing=True)
    sale = _sale(1)
    assert sale.cash_session_id == session.id
    assert [(p.method_name, p.amount) for p in sale.payments] == [('Efectivo', Decimal('1000'))]


def test_zero_payments_not_assigned(ctx):
    user, register = ctx
    make_session(user, register)
    _import([(1, now() - timedelta(minutes=30), [], 'CLOSED')])
    assert _sale(1).cash_session_id is None


def test_practice_session_ignored(ctx):
    user, register = ctx
    make_session(user, register, practice=True)
    _import([(1, now() - timedelta(minutes=30), [('Efectivo', 1000)], 'CLOSED')])
    assert _sale(1).cash_session_id is None


def test_galia_source_ignored(ctx):
    user, register = ctx
    make_session(user, register)
    sale = Sale(fecha=now().date(), creacion=now(), cerrada=now(), estado='Cerrada', total=1000, source='galia')
    db.session.add(sale)
    db.session.flush()
    fudo_cash.link_sale(sale, [{'method_name': 'Efectivo', 'amount': Decimal('1000')}])
    assert sale.cash_session_id is None
    assert sale.payments == []


def test_mixed_payments_parsed():
    payload = fudo_payload([(1, now(), [('Efectivo', 3000), ('Mercado pago', 2000)], 'CLOSED')])
    payments = parse_fudo_payments(payload['data'][0], index_included(payload['included']))
    assert payments == [{'method_name': 'Efectivo', 'amount': Decimal('3000')},
                        {'method_name': 'Mercado pago', 'amount': Decimal('2000')}]


def test_stale_open_session_in_memory_is_rechecked(ctx):
    """Si otra terminal cerró la caja, la importación no le asigna ventas aunque el objeto en memoria diga 'open'."""
    user, register = ctx
    session = make_session(user, register)
    assert session.status == 'open'  # queda cargada en la sesión de SQLAlchemy
    db.session.execute(db.text("UPDATE cash_sessions SET status='closed', closed_at=:t WHERE id=:i"),
                       {'t': now(), 'i': session.id})
    apply_fudo_sales(fudo_payload([(1, now() - timedelta(minutes=30), [('Efectivo', 1000)], 'CLOSED')]))
    db.session.commit()
    assert _sale(1).cash_session_id is None


def test_assigned_sale_of_session_closed_elsewhere_untouched(ctx):
    """Venta ya asignada: si otra terminal cerró la caja, la reimportación no la toca aunque en memoria siga 'open'."""
    user, register = ctx
    session = make_session(user, register)
    when = now() - timedelta(minutes=30)
    _import([(1, when, [('Efectivo', 1000)], 'CLOSED')])
    assert session.status == 'open'
    db.session.execute(db.text("UPDATE cash_sessions SET status='closed', closed_at=:t WHERE id=:i"),
                       {'t': now(), 'i': session.id})
    apply_fudo_sales(fudo_payload([(1, when, [('Efectivo', 400), ('Mercado pago', 600)], 'CLOSED')]), True)
    db.session.commit()
    assert [(p.method_name, p.amount) for p in _sale(1).payments] == [('Efectivo', Decimal('1000'))]
