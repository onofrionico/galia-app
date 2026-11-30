"""La caja trae de Fudo las ventas del turno; si Fudo falla o está apagado, avisa sin trabar el cierre."""
from datetime import timedelta

import pytest

from app.extensions import db
from app.models import Sale
from app.services import cutover
from app.services.pos import fudo_cash
from app.services.pos.common import now
from app.services.pos.errors import PosError
from cash_helpers import make_register
from fudo_cash_helpers import fudo_payload, make_session
from pos_helpers import auth_headers, make_user, pos_app  # noqa: F401


class FakeClient:
    calls = []

    def __init__(self, payload=None, error=None):
        self.payload, self.error = payload, error

    def get_all_sales_with_included(self, start_date=None, end_date=None, states=('CLOSED',)):
        FakeClient.calls.append({'start_date': start_date, 'end_date': end_date, 'states': states})
        if self.error:
            raise self.error
        return self.payload


@pytest.fixture
def ctx(pos_app):
    FakeClient.calls = []
    user = make_user('caja@test.com', modules=('POS',))
    return user, make_session(user, make_register())


def test_sync_imports_and_assigns(ctx):
    _user, session = ctx
    payload = fudo_payload([(1, now() - timedelta(minutes=10), [('Efectivo Pedidos Ya', 12500)], 'CLOSED')])
    result = fudo_cash.sync_session(session, client_factory=lambda **kw: FakeClient(payload))
    assert result['ok'] is True and result['imported'] == 1 and result['error'] is None
    assert Sale.query.filter_by(external_id=1).one().cash_session_id == session.id
    assert session.fudo_synced_at is not None
    assert FakeClient.calls[0]['states'] == ('CLOSED', 'CANCELED')


def test_sync_fudo_off_returns_warning(ctx):
    _user, session = ctx
    cutover.get_settings().fudo_off = True
    db.session.commit()
    result = fudo_cash.sync_session(session, client_factory=lambda **kw: FakeClient({'data': []}))
    assert result == {'ok': False, 'imported': 0, 'updated': 0, 'synced_at': None, 'error': 'Fudo está apagado'}
    assert FakeClient.calls == []


def test_sync_client_error_does_not_raise(ctx):
    _user, session = ctx
    result = fudo_cash.sync_session(session, client_factory=lambda **kw: FakeClient(error=RuntimeError('timeout')))
    assert result['ok'] is False
    assert result['error'] == 'No se pudieron traer las ventas de Fudo'
    assert session.fudo_synced_at is None


def test_sync_closed_session_rejected(ctx):
    _user, session = ctx
    session.status, session.closed_at = 'closed', now()
    db.session.commit()
    with pytest.raises(PosError):
        fudo_cash.sync_session(session, client_factory=lambda **kw: FakeClient({'data': []}))


def test_sync_endpoint_cashier_allowed(ctx, pos_app, monkeypatch):
    user, session = ctx
    monkeypatch.setattr(fudo_cash, 'FudoClient', lambda **kw: FakeClient({'data': [], 'included': []}))
    client = pos_app.test_client()
    response = client.post(f'/api/v1/pos/cash/sessions/{session.id}/fudo-sync', headers=auth_headers(client, user))
    assert response.status_code == 200
    assert response.get_json()['ok'] is True
