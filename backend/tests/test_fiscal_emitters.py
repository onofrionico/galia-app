"""Varias razones sociales: derivación por medio de pago, una factura por razón social, límites y avisos."""
from datetime import date
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Invoice, Notification
from app.services.fiscal import arca, billing, guard, invoice_service
from app.services.fiscal import settings as fs
from app.services.fiscal.arca.fake import FakeArca
from app.services.pos.errors import PosError
from app.services.pos.serializers import sale_to_dict
from fiscal_helpers import OTHER_CUIT, closed_sale, configure_fiscal, second_emitter
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401
from print_helpers import make_printer

BASE = '/api/v1/fiscal'


@pytest.fixture
def ctx(pos_app, monkeypatch):
    FakeArca.reset()
    monkeypatch.setattr(arca, 'get_gateway', lambda settings: FakeArca(settings.cuit))
    user = make_user('caja@test.com', modules=('POS', 'Anular'))
    cat = make_catalog()
    _salon, t1, t2 = make_floor()
    main = configure_fiscal()
    other = second_emitter()
    make_printer('Térmica caja', cashier=True)
    # La tarjeta la factura Galia (no otro sistema) con la otra razón social.
    cat.debito.invoiced_externally = False
    cat.debito.fiscal_emitter_id = other.id
    db.session.commit()
    return user, cat, t1, t2, main, other


def test_split_sale_gets_one_invoice_per_emitter(ctx):
    user, cat, t1, _t2, main, other = ctx
    sale = closed_sale(user, cat, t1, amount_cash=1000, amount_card=800)
    preview = invoice_service.preview(sale.id)
    assert [(g['emitter_id'], g['amount']) for g in preview['groups']] == [(main.id, '1000.00'), (other.id, '800.00')]
    assert preview['amount'] == '1800.00' and all(g['ready'] for g in preview['groups'])

    first = invoice_service.issue(user, sale.id, None)
    assert first.emitter_id == main.id and first.total == Decimal('1000.00') and first.number == 1
    assert sale_to_dict(sale)['invoice_remaining'] is True
    second = invoice_service.issue(user, sale.id, None)
    assert second.emitter_id == other.id and second.total == Decimal('800.00')
    # Cada razón social numera por su lado (y con su CUIT y punto de venta).
    assert second.number == 1 and second.point_of_sale == 3 and (OTHER_CUIT, 3, 11) in FakeArca.issued
    data = sale_to_dict(sale)
    assert data['invoice_remaining'] is False
    assert [i['emitter_name'] for i in data['invoices']] == ['Galia Café', 'Socia']
    assert invoice_service.preview(sale.id)['groups'] == []
    with pytest.raises(PosError) as error:
        invoice_service.issue(user, sale.id, None)
    assert 'ya tiene 2 facturas' in error.value.message


def test_payment_method_routed_to_not_invoice(ctx):
    user, cat, t1, t2, main, other = ctx
    data = fs.update_routing({'methods': {str(cat.debito.id): fs.NOT_INVOICED}})
    db.session.commit()
    card = next(m for m in data['methods'] if m['id'] == cat.debito.id)
    assert card['invoiced_externally'] is True and card['emitter_id'] is None
    # Venta mixta: solo se factura el efectivo.
    sale = closed_sale(user, cat, t1, amount_cash=1000, amount_card=800)
    assert [(g['emitter_id'], g['amount']) for g in invoice_service.preview(sale.id)['groups']] == [
        (main.id, '1000.00')]
    invoice = invoice_service.issue(user, sale.id, None)
    assert invoice.total == Decimal('1000.00') and sale_to_dict(sale)['invoice_remaining'] is False
    # Todo con tarjeta: no hay nada para facturar.
    card_only = closed_sale(user, cat, t2, amount_card=1800)
    assert invoice_service.preview(card_only.id)['groups'] == []
    with pytest.raises(PosError) as error:
        invoice_service.issue(user, card_only.id, None)
    assert error.value.message == 'Lo cobrado en esta venta no se factura desde Galia'
    db.session.rollback()
    # Volver a derivarlo a una razón social lo vuelve a facturar.
    fs.update_routing({'methods': {str(cat.debito.id): other.id}})
    db.session.commit()
    assert [(g['emitter_id'], g['amount']) for g in invoice_service.preview(card_only.id)['groups']] == [
        (other.id, '1800.00')]


def test_issue_for_a_specific_emitter_and_credit_note_keeps_the_emitter(ctx):
    user, cat, t1, _t2, main, other = ctx
    sale = closed_sale(user, cat, t1, amount_cash=1000, amount_card=800)
    card_invoice = invoice_service.issue(user, sale.id, None, emitter_id=other.id)
    assert card_invoice.emitter_id == other.id
    with pytest.raises(PosError) as error:
        invoice_service.issue(user, sale.id, None, emitter_id=other.id)
    assert error.value.message == 'No queda nada para facturar con Socia'
    db.session.rollback()
    credit = invoice_service.cancel(user, card_invoice.id)
    assert credit.emitter_id == other.id and credit.status == 'authorized' and credit.voucher_type == 13
    # Anulada la factura, esos pagos vuelven a quedar para facturar con su razón social.
    groups = invoice_service.preview(sale.id)['groups']
    assert [(g['emitter_id'], g['amount']) for g in groups] == [(main.id, '1000.00'), (other.id, '800.00')]


def test_payment_in_an_invoice_of_any_emitter_cannot_be_cancelled(ctx):
    user, cat, t1, _t2, _main, other = ctx
    sale = closed_sale(user, cat, t1, amount_cash=1000, amount_card=800)
    invoice_service.issue(user, sale.id, None, emitter_id=other.id)
    card = next(p for p in sale.payments if p.payment_method_id == cat.debito.id)
    with pytest.raises(PosError) as error:
        guard.ensure_payment_can_be_cancelled(card)
    assert 'Factura C 00003-00000001' in error.value.message


def test_changing_the_default_moves_unrouted_methods(ctx):
    user, cat, t1, t2, main, other = ctx
    fs.set_default(other)
    db.session.commit()
    assert fs.get_settings().id == other.id and not db.session.get(type(main), main.id).is_default
    invoice = invoice_service.issue(user, closed_sale(user, cat, t1).id, None)
    assert invoice.emitter_id == other.id
    # Una razón social desactivada no recibe nada: lo suyo va a la predeterminada.
    cat.debito.fiscal_emitter_id = main.id
    fs.update_settings({'is_active': False}, main)
    db.session.commit()
    sale = closed_sale(user, cat, t2, amount_card=1800)
    assert [g['emitter_id'] for g in invoice_service.preview(sale.id)['groups']] == [other.id]


def test_default_cannot_be_deactivated_or_deleted_and_used_emitters_cannot_be_deleted(ctx):
    user, cat, t1, _t2, main, other = ctx
    with pytest.raises(PosError):
        fs.update_settings({'is_active': False}, main)
    with pytest.raises(PosError):
        fs.delete_emitter(main)
    invoice_service.issue(user, closed_sale(user, cat, t1, amount_card=1800).id, None)
    with pytest.raises(PosError) as error:
        fs.delete_emitter(other)
    assert 'desactivala' in error.value.message
    fresh = fs.create_emitter({'alias': 'Nueva'})
    cat.efectivo.fiscal_emitter_id = fresh.id
    db.session.commit()
    fs.delete_emitter(fresh)
    db.session.commit()
    assert cat.efectivo.fiscal_emitter_id is None


def test_same_cuit_and_point_of_sale_is_refused(ctx):
    _user, _cat, _t1, _t2, main, other = ctx
    with pytest.raises(PosError) as error:
        fs.update_settings({'cuit': main.cuit, 'point_of_sale': main.point_of_sale}, other)
    assert 'mismo punto de venta' in error.value.message


def _authorized(emitter, user, total, day, kind='invoice'):
    invoice = Invoice(kind=kind, emitter_id=emitter.id, voucher_type=13 if kind == 'credit_note' else 11,
                      environment=emitter.environment, point_of_sale=emitter.point_of_sale,
                      number=Invoice.query.count() + 1, receiver_doc_type=99, receiver_doc_number='0',
                      receiver_name='Consumidor final', receiver_iva_condition='consumidor_final',
                      detail_mode='generic', lines=[], total=Decimal(total), net=Decimal(total), iva=Decimal('0'),
                      iva_rate=Decimal('0'), voucher_date=day, status='authorized', request={}, created_by=user.id,
                      created_at=fs.now())
    db.session.add(invoice)
    db.session.commit()
    return invoice


def test_recategorization_periods():
    # De enero a junio se controla el corte de junio (julio–junio); de julio a diciembre, el de diciembre.
    december = billing.Period.containing(date(2026, 12, 3))
    assert (december.start, december.end, december.key) == (date(2026, 1, 1), date(2026, 12, 31), '2026-12')
    june = billing.Period.containing(date(2027, 2, 1))
    assert (june.start, june.end, june.key) == (date(2026, 7, 1), date(2027, 6, 30), '2027-06')
    assert june.months()[0] == (2026, 7) and june.months()[-1] == (2027, 6)
    assert december.previous.key == '2026-06' and june.previous.key == '2026-12'
    assert billing.Period.containing(date(2026, 6, 30)).key == '2026-06'
    assert billing.Period.containing(date(2026, 7, 1)).key == '2026-12'
    assert billing.Period.parse('2026-06').label == 'jul 2025 – jun 2026 (corte jun 2026)'
    with pytest.raises(PosError):
        billing.Period.parse('2026-03')
    assert [p['key'] for p in billing.period_choices(date(2026, 12, 3))] == [
        '2026-12', '2026-06', '2025-12', '2025-06', '2024-12', '2024-06']


def test_billing_summary_against_the_limit_until_the_next_cut(ctx):
    user, _cat, _t1, _t2, main, other = ctx
    main.annual_limit = Decimal('880000')
    main.limit_warning_pct = 90
    db.session.commit()
    _authorized(main, user, '999999', date(2025, 6, 30))  # período anterior (corte jun 2025)
    _authorized(main, user, '300000', date(2025, 7, 15))
    _authorized(main, user, '400000', date(2026, 3, 10))
    _authorized(main, user, '50000', date(2026, 3, 11), kind='credit_note')
    _authorized(main, user, '100000', date(2026, 4, 2))
    _authorized(main, user, '1', date(2026, 7, 1))  # período siguiente (corte dic 2026)
    _authorized(other, user, '5000', date(2026, 4, 2))  # otra razón social
    # El 30/4/2026 se controla el corte de junio 2026: julio 2025 a junio 2026.
    data = billing.summary(main, today=date(2026, 4, 30))
    assert data['period']['key'] == '2026-06' and data['in_progress'] is True
    assert data['total'] == '750000.00' and data['used_pct'] == 85.2
    assert data['remaining'] == '130000.00' and data['months_left'] == 3  # abril, mayo y junio
    # Para no pasarse: lo que queda + lo ya facturado este mes, repartido en abril..junio.
    assert data['monthly_budget'] == '76666.67'
    assert data['source'] == 'galia'  # sin sincronizar con ARCA: lo emitido desde Galia
    assert data['months'][0] == {'year': 2025, 'month': 7, 'invoiced': '300000.00', 'credited': '0.00',
                                 'net': '300000.00', 'other_systems': '0.00'}
    assert data['months'][8] == {'year': 2026, 'month': 3, 'invoiced': '400000.00', 'credited': '50000.00',
                                 'net': '350000.00', 'other_systems': '0.00'}
    assert data['current_month'] == '100000.00'
    # 750.000 en 304 días: al ritmo actual llega al corte arriba del tope.
    assert data['status'] == 'projected_over' and data['projection'] == '900493.00'
    assert any('llegaría al corte de jun 2026' in a['message'] for a in data['alerts'])
    assert any('Este mes' in a['message'] for a in data['alerts'])
    # Corte anterior (dic 2025, enero–diciembre 2025): los períodos se superponen seis meses.
    assert data['previous']['key'] == '2025-12' and data['previous']['total'] == '1299999.00'
    assert data['previous']['exceeded'] is True

    _authorized(main, user, '50000', date(2026, 4, 20))
    assert billing.summary(main, today=date(2026, 4, 30))['status'] == 'warning'
    _authorized(main, user, '100000', date(2026, 4, 25))
    exceeded = billing.summary(main, today=date(2026, 4, 30))
    assert exceeded['status'] == 'exceeded' and exceeded['alerts'][0]['level'] == 'danger'
    assert 'corte de jun 2026' in exceeded['alerts'][0]['message']
    # Un período cerrado: sin meses por delante ni presupuesto mensual.
    closed = billing.summary(main, billing.Period.parse('2025-06'), today=date(2026, 4, 30))
    assert closed['total'] == '999999.00' and closed['months_left'] == 0 and closed['monthly_budget'] is None
    assert closed['status'] == 'exceeded'
    assert billing.summary(other, today=date(2026, 4, 30))['status'] == 'no_limit'


def test_admins_are_notified_once_per_level_and_period(ctx):
    user, _cat, _t1, _t2, main, _other = ctx
    admin = make_user('admin@test.com', role='admin')
    main.environment = 'produccion'
    main.annual_limit = Decimal('1000')
    db.session.commit()
    today = billing.get_current_date_argentina()
    _authorized(main, user, '850', today)
    assert billing.notify_limits(main) == 'warning'
    assert billing.notify_limits(main) is None
    _authorized(main, user, '200', today)
    assert billing.notify_limits(main) == 'exceeded'
    notes = Notification.query.filter_by(user_id=admin.id, type='fiscal_limit').order_by(Notification.id).all()
    cut = billing.Period.containing(today).cut
    assert [n.title for n in notes] == [f'Galia Café: cerca del tope (corte {cut})',
                                        f'Galia Café: superó el tope (corte {cut})']
    assert 'por mes' in notes[0].message


def test_homologacion_never_notifies(ctx):
    user, _cat, _t1, _t2, main, _other = ctx
    make_user('admin@test.com', role='admin')
    main.annual_limit = Decimal('100')
    db.session.commit()
    _authorized(main, user, '500', billing.get_current_date_argentina())
    assert billing.notify_limits(main) is None and Notification.query.count() == 0


def test_emitters_routing_and_billing_api(ctx, pos_app):
    _user, cat, _t1, _t2, main, other = ctx
    client = pos_app.test_client()
    admin = auth_headers(client, make_user('admin@test.com', role='admin'))
    listed = client.get(f'{BASE}/emitters', headers=admin).get_json()['emitters']
    assert [(e['id'], e['is_default']) for e in listed] == [(main.id, True), (other.id, False)]
    created = client.post(f'{BASE}/emitters', json={'alias': 'Tercera', 'annual_limit': '5000000',
                                                    'limit_warning_pct': 90}, headers=admin)
    assert created.status_code == 201 and created.get_json()['annual_limit'] == '5000000.00'
    third = created.get_json()['id']
    assert client.put(f'{BASE}/emitters/{third}', json={'limit_warning_pct': 0}, headers=admin).status_code == 400
    assert client.post(f'{BASE}/emitters/{third}/homologacion/csr', headers=admin).status_code == 400  # sin CUIT
    routing = client.put(f'{BASE}/routing', json={'methods': {str(cat.efectivo.id): third}}, headers=admin)
    assert routing.status_code == 200
    assert next(m for m in routing.get_json()['methods'] if m['id'] == cat.efectivo.id)['emitter_id'] == third
    assert client.put(f'{BASE}/routing', json={'methods': {'999': None}}, headers=admin).status_code == 404
    assert client.post(f'{BASE}/emitters/{other.id}/default', headers=admin).get_json()['is_default'] is True
    assert client.delete(f'{BASE}/emitters/{other.id}', headers=admin).status_code == 400
    assert client.delete(f'{BASE}/emitters/{third}', headers=admin).status_code == 200
    overview = client.get(f'{BASE}/billing?period=2026-06', headers=admin).get_json()
    assert overview['period']['key'] == '2026-06' and len(overview['periods']) == 6
    assert {e['emitter_id'] for e in overview['emitters']} == {main.id, other.id}
    assert client.get(f'{BASE}/billing?period=2026-05', headers=admin).status_code == 400
    cashier = auth_headers(client, make_user('caja2@test.com', modules=('POS',)))
    assert client.get(f'{BASE}/billing', headers=cashier).status_code == 403
    assert client.get(f'{BASE}/emitters', headers=cashier).status_code == 403
