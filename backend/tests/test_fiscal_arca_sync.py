"""ARCA como fuente de verdad: sincronización de comprobantes de todos los puntos de venta del CUIT."""
from datetime import date
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import ArcaSyncCursor, ArcaVoucher
from app.services.fiscal import arca, arca_sync, billing, invoice_service
from app.services.fiscal.arca import ArcaUnavailable
from app.services.fiscal.arca.fake import FakeArca
from fiscal_helpers import CUIT, closed_sale, configure_fiscal
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401
from print_helpers import make_printer

TODAY = date(2026, 12, 4)  # período actual: ene–dic 2026; anterior: jul 2025–jun 2026 (se baja desde 1/7/2025)
MP_POS = 7  # punto de venta que usa otro sistema (ej. MercadoPago) con el mismo CUIT


@pytest.fixture
def ctx(pos_app, monkeypatch):
    FakeArca.reset()
    monkeypatch.setattr(arca, 'get_gateway', lambda settings: FakeArca(settings.cuit))
    monkeypatch.setattr(invoice_service, 'get_current_date_argentina', lambda: TODAY)
    user = make_user('caja@test.com', modules=('POS', 'Anular'))
    cat = make_catalog()
    _salon, t1, t2 = make_floor()
    emitter = configure_fiscal()
    make_printer('Térmica caja', cashier=True)
    return user, cat, t1, t2, emitter


def _other_system():
    FakeArca.add(CUIT, MP_POS, 11, date(2025, 3, 10), 9999)  # antes del horizonte: no se baja
    FakeArca.add(CUIT, MP_POS, 11, date(2025, 8, 1), 1000)
    FakeArca.add(CUIT, MP_POS, 11, date(2026, 2, 1), 2000)
    FakeArca.add(CUIT, MP_POS, 11, date(2026, 11, 20), 3000)
    FakeArca.add(CUIT, MP_POS, 13, date(2026, 11, 21), 500)  # nota de crédito: resta


def test_sync_brings_other_systems_and_reuses_galia_invoices(ctx):
    user, cat, t1, t2, emitter = ctx
    galia = [invoice_service.issue(user, closed_sale(user, cat, t).id, None) for t in (t1, t2)]
    _other_system()
    FakeArca.queries = 0
    result = arca_sync.sync_emitter(emitter, today=TODAY)
    assert result['complete'] is True and result['error'] is None and result['points_of_sale'] == [5, MP_POS]
    assert result['fetched'] == 4 and result['pending'] == 0
    # Lo de Galia ya estaba registrado al autorizarse: no se le vuelve a preguntar a ARCA.
    vouchers = ArcaVoucher.query.order_by(ArcaVoucher.point_of_sale, ArcaVoucher.voucher_type,
                                          ArcaVoucher.number).all()
    assert [(v.point_of_sale, v.voucher_type, v.number, v.from_galia) for v in vouchers] == [
        (5, 11, 1, True), (5, 11, 2, True),
        (MP_POS, 11, 2, False), (MP_POS, 11, 3, False), (MP_POS, 11, 4, False), (MP_POS, 13, 1, False)]
    assert all(v.cae for v in vouchers) and {v.number for v in vouchers if v.from_galia} == {g.number for g in galia}
    # Punto de partida por búsqueda binaria (3 consultas en facturas del PV 7, 1 en notas de crédito) + una por
    # comprobante de otro sistema. Ninguna sobre el punto de venta de Galia.
    assert FakeArca.queries == 3 + 1 + 4
    assert db.session.get(type(emitter), emitter.id).arca_synced_at is not None

    again = arca_sync.sync_emitter(emitter, today=TODAY)
    assert again['fetched'] == 0 and again['complete'] is True
    FakeArca.add(CUIT, MP_POS, 11, date(2026, 12, 4), 700)
    assert arca_sync.sync_emitter(emitter, today=TODAY)['fetched'] == 1


def test_billing_uses_arca_once_synced(ctx):
    user, cat, t1, _t2, emitter = ctx
    invoice_service.issue(user, closed_sale(user, cat, t1).id, None)  # $1800 desde Galia, fecha de hoy
    _other_system()
    before = billing.summary(emitter, today=TODAY)
    assert before['source'] == 'galia' and before['total'] == '1800.00' and before['other_systems_total'] == '0.00'
    arca_sync.sync_emitter(emitter, today=TODAY)
    after = billing.summary(emitter, today=TODAY)
    # Ene–dic 2026: 2000 + 3000 − 500 de otro sistema + 1800 de Galia.
    assert after['source'] == 'arca' and after['total'] == '6300.00' and after['other_systems_total'] == '4500.00'
    assert after['covers_period'] is True and after['sync']['since'] == '2025-07-01'
    november = next(m for m in after['months'] if (m['year'], m['month']) == (2026, 11))
    assert november == {'year': 2026, 'month': 11, 'invoiced': '3000.00', 'credited': '500.00', 'net': '2500.00',
                        'other_systems': '2500.00'}
    # El corte anterior (jul 2025–jun 2026) también sale de ARCA; lo de marzo 2025 quedó fuera del horizonte.
    assert after['previous']['total'] == '3000.00'
    older = billing.summary(emitter, billing.Period.parse('2025-06'), today=TODAY)
    assert older['covers_period'] is False


def test_sync_is_resumable_within_a_budget(ctx):
    _user, _cat, _t1, _t2, emitter = ctx
    for month in range(1, 11):
        FakeArca.add(CUIT, MP_POS, 11, date(2026, month, 5), 100)
    first = arca_sync.sync_emitter(emitter, max_queries=6, today=TODAY)
    assert first['complete'] is False and first['pending'] > 0 and first['error'] is None
    assert db.session.get(type(emitter), emitter.id).arca_synced_at is None
    rest = arca_sync.sync_emitter(emitter, today=TODAY)
    assert rest['complete'] is True
    assert ArcaVoucher.query.filter_by(point_of_sale=MP_POS).count() == 10
    cursor = ArcaSyncCursor.query.filter_by(point_of_sale=MP_POS, voucher_type=11).one()
    assert cursor.synced_number == cursor.last_number == 10


def test_arca_down_is_recorded_and_billing_keeps_working(ctx, monkeypatch):
    user, cat, t1, _t2, emitter = ctx
    invoice_service.issue(user, closed_sale(user, cat, t1).id, None)

    class Down(FakeArca):
        def points_of_sale(self):
            raise ArcaUnavailable('timeout')

    result = arca_sync.sync_emitter(emitter, gateway=Down(CUIT), today=TODAY)
    assert result['complete'] is False and result['error'].startswith('ARCA: timeout')
    data = billing.summary(emitter, today=TODAY)
    assert data['source'] == 'galia' and data['total'] == '1800.00'
    assert data['sync']['error'].startswith('ARCA: timeout')


def test_sync_endpoint_is_admin_only(ctx, pos_app):
    _user, _cat, _t1, _t2, emitter = ctx
    _other_system()
    client = pos_app.test_client()
    admin = auth_headers(client, make_user('admin@test.com', role='admin'))
    cashier = auth_headers(client, make_user('caja2@test.com', modules=('POS',)))
    url = f'/api/v1/fiscal/emitters/{emitter.id}/arca-sync'
    assert client.post(url, headers=cashier).status_code == 403
    response = client.post(url, headers=admin)
    assert response.status_code == 200 and response.get_json()['complete'] is True
    overview = client.get('/api/v1/fiscal/billing', headers=admin).get_json()
    assert overview['emitters'][0]['source'] == 'arca'
    assert Decimal(overview['emitters'][0]['other_systems_total']) != 0


def test_parse_points_of_sale():
    from app.services.fiscal.arca import wsfe
    data = {'ResultGet': {'PtoVenta': [{'Nro': 5, 'EmisionTipo': 'CAE - RECE', 'Bloqueado': 'N', 'FchBaja': 'NULL'},
                                       {'Nro': 7, 'EmisionTipo': 'CAE - RECE', 'Bloqueado': 'S',
                                        'FchBaja': '20250101'}]}}
    assert [(p['number'], p['blocked']) for p in wsfe.parse_points_of_sale(data)] == [(5, False), (7, True)]
    assert wsfe.parse_points_of_sale({'Errors': {'Err': [{'Code': 602, 'Msg': 'Sin Resultados'}]}}) == []
