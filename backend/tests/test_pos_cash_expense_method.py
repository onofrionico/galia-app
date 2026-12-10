"""Gastos de caja con medio de pago: en efectivo salen de la caja; con otro medio solo quedan registrados."""
import pytest

from app.extensions import db
from app.models import Expense, ExpenseCategory
from app.services.pos import cash_service
from app.services.pos.cash_serializers import movement_to_dict
from app.services.pos.errors import PosError
from cash_helpers import make_register
from pos_helpers import auth_headers, make_catalog, make_user, pos_app  # noqa: F401


@pytest.fixture
def ctx(pos_app):
    user = make_user('caja@test.com', modules=('POS',))
    cat = make_catalog()
    category = ExpenseCategory(name='Insumos')
    db.session.add(category)
    db.session.commit()
    session = cash_service.open_session(user, make_register().id, '1000')
    return user, cat, category, session


def test_expense_defaults_to_cash(ctx):
    user, cat, category, session = ctx
    session = cash_service.add_movement(user, session.id, 'expense', 100, 'Hielo', category_id=category.id)
    assert Expense.query.one().medio_pago == 'Efectivo'
    assert session.movements[-1].payment_method_id == cat.efectivo.id
    assert cash_service.session_summary(session)['cash']['expected'] == 900.0


def test_non_cash_expense_does_not_touch_cash(ctx):
    user, cat, category, session = ctx
    session = cash_service.add_movement(user, session.id, 'expense', 100, 'Hielo', category_id=category.id,
                                        payment_method_id=cat.debito.id)
    assert Expense.query.one().medio_pago == 'Débito'
    summary = cash_service.session_summary(session)
    assert summary['cash']['expected'] == 1000.0 and summary['cash']['expenses'] == 0.0
    data = movement_to_dict(session.movements[-1])
    assert data['payment_method_name'] == 'Débito' and data['affects_cash'] is False


def test_inactive_method_rejected(ctx):
    user, cat, category, session = ctx
    cat.debito.is_active = False
    db.session.commit()
    with pytest.raises(PosError) as error:
        cash_service.add_movement(user, session.id, 'expense', 100, 'Hielo', category_id=category.id,
                                  payment_method_id=cat.debito.id)
    assert error.value.status == 400


def test_api_accepts_payment_method(pos_app, ctx):
    user, cat, category, session = ctx
    client = pos_app.test_client()
    response = client.post(
        f'/api/v1/pos/cash/sessions/{session.id}/movements', headers=auth_headers(client, user),
        json={'kind': 'expense', 'amount': 50, 'reason': 'Pan', 'category_id': category.id,
              'payment_method_id': cat.debito.id})
    assert response.status_code == 200, response.get_json()
    assert Expense.query.one().medio_pago == 'Débito'
