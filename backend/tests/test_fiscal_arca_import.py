"""Importación del archivo de "Mis Comprobantes" → Emitidos que se descarga de ARCA (CSV o Excel)."""
import io
from datetime import date

import pytest
from openpyxl import Workbook

from app.extensions import db
from app.models import ArcaImport, ArcaVoucher
from app.services.fiscal import arca, arca_import, billing, invoice_service
from app.services.fiscal.arca.fake import FakeArca
from app.services.pos.errors import PosError
from fiscal_helpers import CUIT, OTHER_CUIT, closed_sale, configure_fiscal
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401
from print_helpers import make_printer

TODAY = date(2026, 12, 4)  # período actual: ene–dic 2026

HEADER = ('Fecha;Tipo;Punto de Venta;Número Desde;Número Hasta;Cód. Autorización;Tipo Doc. Receptor;'
          'Nro. Doc. Receptor;Denominación Receptor;Tipo Cambio;Moneda;Imp. Neto Gravado;Imp. Neto No Gravado;'
          'Imp. Op. Exentas;IVA;Imp. Total')


def _csv(*lines, title=f'Mis Comprobantes Emitidos - CUIT {CUIT}'):
    text = '\r\n'.join(([title] if title else []) + [HEADER, *lines]) + '\r\n'
    return text.encode('cp1252')


ROWS = (
    '10/02/2026;11 - Factura C;7;15;15;76123456789012;99;0;Consumidor Final;1;$;0;0;0;0;12.500,50',
    '03/11/2026;11 - Factura C;7;16;16;76123456789013;80;20111111112;Cliente SA;1;$;0;0;0;0;1.000.000,00',
    '05/11/2026;13 - Nota de Crédito C;7;3;3;76123456789014;99;0;Consumidor Final;1;$;0;0;0;0;-500,50',
    '06/11/2026;11 - Factura C;7;17;17;76123456789015;99;0;Exterior;1000;DOL;0;0;0;0;10,00',
    '07/11/2026;11 - Factura C;7;18;18;;99;0;Sin fecha;1;$;0;0;0;0;',
)


@pytest.fixture
def ctx(pos_app, monkeypatch):
    FakeArca.reset()
    monkeypatch.setattr(arca, 'get_gateway', lambda settings: FakeArca(settings.cuit))
    monkeypatch.setattr(invoice_service, 'get_current_date_argentina', lambda: TODAY)
    monkeypatch.setattr(billing, 'get_current_date_argentina', lambda: TODAY)
    admin = make_user('admin@test.com', role='admin')
    emitter = configure_fiscal(environment='produccion')
    return admin, emitter


def test_imports_csv_and_billing_uses_it(ctx):
    admin, emitter = ctx
    before = billing.summary(emitter, today=TODAY)
    assert before['source'] == 'galia' and before['total'] == '0.00'

    result = arca_import.import_file(emitter, admin, _csv(*ROWS, ROWS[0]), 'comprobantes.csv')
    assert (result['rows'], result['inserted'], result['updated'], result['unchanged']) == (4, 4, 0, 0)
    assert result['skipped'] == 1 and result['skipped_rows'][0]['line'] == 7
    assert 'importe vacío' in result['skipped_rows'][0]['reason']
    assert (result['date_from'], result['date_to']) == ('2026-02-10', '2026-11-06')
    vouchers = {(v.voucher_type, v.number): v for v in ArcaVoucher.query.all()}
    assert str(vouchers[(11, 15)].total) == '12500.50' and vouchers[(11, 15)].cae == '76123456789012'
    assert str(vouchers[(11, 16)].total) == '1000000.00' and vouchers[(11, 16)].doc_number == '20111111112'
    assert str(vouchers[(13, 3)].total) == '500.50'  # el signo lo da el tipo
    assert str(vouchers[(11, 17)].total) == '10000.00'  # USD 10 a 1000
    assert all(v.loaded_from == 'csv' and not v.from_galia and v.environment == 'produccion'
               for v in vouchers.values())

    data = billing.summary(emitter, today=TODAY)
    assert data['source'] == 'arca' and data['total'] == '1022000.00'
    assert data['other_systems_total'] == '1022000.00'
    # El archivo empieza en febrero: enero no está cubierto.
    assert data['sync']['since'] == '2026-02-01' and data['covers_period'] is False
    assert data['sync']['last_import']['inserted'] == 4
    november = next(m for m in data['months'] if m['month'] == 11)
    assert (november['invoiced'], november['credited']) == ('1010000.00', '500.50')


def test_reimport_updates_and_recognizes_galia_invoices(ctx):
    admin, emitter = ctx
    user = make_user('caja@test.com', modules=('POS',))
    cat = make_catalog()
    _salon, t1, _t2 = make_floor()
    make_printer('Térmica caja', cashier=True)
    galia = invoice_service.issue(user, closed_sale(user, cat, t1).id, None)
    galia_row = (f'{TODAY:%d/%m/%Y};11 - Factura C;{galia.point_of_sale};{galia.number};{galia.number};{galia.cae};'
                 f'99;0;Consumidor Final;1;$;0;0;0;0;1800,00')
    january = '05/01/2026;11 - Factura C;7;1;1;1;99;0;CF;1;$;0;0;0;0;100,00'
    first = arca_import.import_file(emitter, admin, _csv(galia_row, january), 'enero.csv')
    # Lo emitido por Galia ya estaba entre los comprobantes de ARCA: no se duplica.
    assert (first['inserted'], first['unchanged']) == (1, 1)
    assert ArcaVoucher.query.filter_by(from_galia=True).count() == 1

    corrected = january.replace('100,00', '150,00')
    again = arca_import.import_file(emitter, admin, _csv(galia_row, corrected), 'enero.csv')
    assert (again['inserted'], again['updated'], again['unchanged']) == (0, 1, 1)
    data = billing.summary(emitter, today=TODAY)
    assert data['total'] == '1950.00' and data['other_systems_total'] == '150.00' and data['covers_period'] is True
    assert ArcaImport.query.count() == 2


def test_imports_excel_with_title_rows(ctx):
    admin, emitter = ctx
    book = Workbook()
    sheet = book.active
    sheet.append([f'Mis Comprobantes Emitidos - CUIT {CUIT[:2]}-{CUIT[2:10]}-{CUIT[10]}'])
    sheet.append([])
    sheet.append(['Fecha de Emisión', 'Tipo de Comprobante', 'Punto de Venta', 'Número Desde', 'Número Hasta',
                  'Cód. Autorización', 'Tipo Doc. Receptor', 'Nro. Doc. Receptor', 'Moneda', 'Imp. Total'])
    sheet.append([date(2026, 3, 1), 'Factura C', 2, 10, 10, 76000000000001.0, 'DNI', 30111222.0, 'PES', 2500.75])
    sheet.append(['2026-03-02', 'Nota de Crédito C', 2, 1, 1, None, None, None, '$', 500])
    content = io.BytesIO()
    book.save(content)
    result = arca_import.import_file(emitter, admin, content.getvalue(), 'Mis Comprobantes.xlsx')
    assert (result['inserted'], result['skipped']) == (2, 0)
    invoice = ArcaVoucher.query.filter_by(voucher_type=11).one()
    assert (invoice.point_of_sale, invoice.number, str(invoice.total)) == (2, 10, '2500.75')
    assert (invoice.cae, invoice.doc_type, invoice.doc_number) == ('76000000000001', 96, '30111222')
    assert billing.summary(emitter, today=TODAY)['total'] == '2000.75'


def test_rejects_wrong_cuit_and_unknown_files(ctx):
    admin, emitter = ctx
    with pytest.raises(PosError, match='CUIT'):
        arca_import.import_file(emitter, admin, _csv(ROWS[0], title=f'Mis Comprobantes - CUIT {OTHER_CUIT}'),
                                'a.csv')
    with pytest.raises(PosError, match='CUIT'):
        arca_import.import_file(emitter, admin, _csv(ROWS[0], title=None), f'MCE-{OTHER_CUIT}.csv')
    with pytest.raises(PosError, match='No se reconoce'):
        arca_import.import_file(emitter, admin, b'nombre,precio\npan,10\n', 'otra.csv')
    with pytest.raises(PosError, match='vacío'):
        arca_import.import_file(emitter, admin, b'', 'a.csv')
    with pytest.raises(PosError, match='no tiene comprobantes'):
        arca_import.import_file(emitter, admin, _csv(ROWS[4]), 'a.csv')
    assert ArcaVoucher.query.count() == 0 and ArcaImport.query.count() == 0


def test_homologacion_emitter_shows_imported_production_data(ctx):
    admin, emitter = ctx
    emitter.environment = 'homologacion'
    db.session.commit()
    arca_import.import_file(emitter, admin, _csv(ROWS[1]), 'a.csv')
    data = billing.summary(emitter, today=TODAY)
    assert data['source'] == 'arca' and data['total'] == '1000000.00'


def test_import_endpoint_is_admin_only(ctx, pos_app):
    admin, emitter = ctx
    client = pos_app.test_client()
    cashier = auth_headers(client, make_user('caja2@test.com', modules=('POS',)))
    headers = auth_headers(client, admin)
    url = f'/api/v1/fiscal/emitters/{emitter.id}/arca-import'

    def upload(h, content=_csv(*ROWS[:2])):
        return client.post(url, headers=h, data={'file': (io.BytesIO(content), 'comprobantes.csv')},
                           content_type='multipart/form-data')

    assert upload(cashier).status_code == 403
    assert client.post(url, headers=headers).status_code == 400
    response = upload(headers)
    assert response.status_code == 200 and response.get_json()['inserted'] == 2
    bad = upload(headers, b'cualquier cosa')
    assert bad.status_code == 400 and 'No se reconoce' in bad.get_json()['error']
    overview = client.get('/api/v1/fiscal/billing', headers=headers).get_json()
    assert overview['emitters'][0]['source'] == 'arca'
    assert overview['emitters'][0]['sync']['last_import']['filename'] == 'comprobantes.csv'
