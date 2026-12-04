"""Importa el archivo de "Mis Comprobantes" (emitidos) que se descarga de ARCA: trae todo lo facturado con el
CUIT, también lo emitido desde Comprobantes en línea, la app Facturador u otros sistemas.

Acepta el CSV (separado por ';' o ',', UTF-8 o Latin-1) y el Excel (.xlsx). Busca la fila de encabezados por
nombre de columna, así sirve aunque ARCA agregue un título arriba o cambie el orden de las columnas. Los
comprobantes se guardan en arca_vouchers (entorno producción: "Mis Comprobantes" es siempre lo real). Si un
comprobante ya estaba (traído por el web service o emitido por Galia), se actualiza con lo que dice el archivo.
"""
import csv
import io
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.extensions import db
from app.models import ArcaImport, ArcaVoucher, Invoice
from app.services.fiscal.receivers import valid_cuit
from app.services.pos.common import now
from app.services.pos.errors import bad_request
from app.services.pos.pricing import money

ENVIRONMENT = 'produccion'
MAX_BYTES = 10 * 1024 * 1024
MAX_SKIPPED_LISTED = 20
HEADER_SCAN_ROWS = 15

# Columna -> nombres posibles (normalizados: minúsculas, sin acentos ni signos).
COLUMNS = {
    'date': ('fecha de emision', 'fecha emision', 'fecha'),
    'type': ('tipo de comprobante', 'tipo comprobante', 'tipo'),
    'pos': ('punto de venta', 'pto vta', 'punto venta'),
    'number': ('numero desde', 'nro desde', 'numero', 'nro'),
    'number_to': ('numero hasta', 'nro hasta'),
    'cae': ('cod autorizacion', 'codigo de autorizacion', 'codigo autorizacion', 'cae'),
    'doc_type': ('tipo doc receptor', 'tipo documento receptor'),
    'doc_number': ('nro doc receptor', 'numero doc receptor', 'nro documento receptor'),
    'currency': ('moneda',),
    'rate': ('tipo cambio', 'tipo de cambio'),
    'total': ('imp total', 'importe total', 'total'),
}
REQUIRED = ('date', 'type', 'pos', 'number', 'total')
TYPE_NAMES = {
    'factura a': 1, 'nota de debito a': 2, 'nota de credito a': 3, 'recibo a': 4,
    'factura b': 6, 'nota de debito b': 7, 'nota de credito b': 8, 'recibo b': 9,
    'factura c': 11, 'nota de debito c': 12, 'nota de credito c': 13, 'recibo c': 15,
    'factura m': 51, 'nota de debito m': 52, 'nota de credito m': 53,
}
DOC_TYPE_NAMES = {'cuit': 80, 'cuil': 86, 'dni': 96, 'cdi': 87}
LOCAL_CURRENCY = ('pes', '$', 'ars', '')


class _RowError(Exception):
    pass


def _norm(value):
    text = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9$]+', ' ', text)).strip()


# Lectura del archivo ------------------------------------------------------------------------------------------

def _rows_from_xlsx(content):
    from openpyxl import load_workbook
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:
        raise bad_request('No se pudo leer el Excel: descargalo de nuevo de ARCA')
    return [list(row) for row in workbook.active.iter_rows(values_only=True)]


def _rows_from_csv(content):
    for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    sample = '\n'.join(text.splitlines()[:HEADER_SCAN_ROWS])
    delimiter = max(';,\t', key=sample.count)
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def read_rows(content, filename=''):
    if content[:2] == b'PK' or (filename or '').lower().endswith('.xlsx'):
        return _rows_from_xlsx(content)
    return _rows_from_csv(content)


def _find_header(rows):
    """(índice de la fila de encabezados, {columna: posición})."""
    for index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        names = [_norm(cell) for cell in row]
        found = {}
        for key, aliases in COLUMNS.items():
            for alias in aliases:  # el alias más específico primero
                if alias in names and names.index(alias) not in found.values():
                    found[key] = names.index(alias)
                    break
        if all(key in found for key in REQUIRED):
            return index, found
    raise bad_request('No se reconoce el archivo: tiene que ser el de "Mis Comprobantes" → Emitidos de ARCA '
                      '(con las columnas Fecha, Tipo, Punto de Venta, Número y Imp. Total)')


def _cuits_mentioned(texts):
    found = set()
    for text in texts:
        for match in re.findall(r'\b\d{2}-?\d{8}-?\d\b', str(text or '')):
            digits = match.replace('-', '')
            if valid_cuit(digits):
                found.add(digits)
    return found


# Valores ------------------------------------------------------------------------------------------------------

def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or '').strip()
    for fmt in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%y'):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    raise _RowError(f'fecha inválida ({text or "vacía"})')


def _amount(value):
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return Decimal(str(value))
    text = re.sub(r'[\s$]', '', str(value or ''))
    if not text:
        raise _RowError('importe vacío')
    if ',' in text and '.' in text:
        decimal_mark = ',' if text.rfind(',') > text.rfind('.') else '.'
        text = text.replace('.' if decimal_mark == ',' else ',', '').replace(',', '.')
    elif ',' in text:
        text = text.replace(',', '.')
    elif re.fullmatch(r'-?\d{1,3}(\.\d{3})+', text):
        text = text.replace('.', '')  # 1.234.567: separador de miles
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise _RowError(f'importe inválido ({value})')
    if not number.is_finite():
        raise _RowError(f'importe inválido ({value})')
    return number


def _int(value, label):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    match = re.match(r'\s*(\d+)', str(value or ''))
    if not match:
        raise _RowError(f'{label} inválido ({value or "vacío"})')
    return int(match.group(1))


def _voucher_type(value):
    """'11 - Factura C', '11' o 'Factura C' -> 11."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    match = re.match(r'\s*(\d+)', str(value or ''))
    if match:
        return int(match.group(1))
    name = _norm(value)
    if name in TYPE_NAMES:
        return TYPE_NAMES[name]
    raise _RowError(f'tipo de comprobante desconocido ({value or "vacío"})')


def _doc_type(value):
    if value in (None, ''):
        return None
    try:
        return _int(value, 'tipo de documento')
    except _RowError:
        return DOC_TYPE_NAMES.get(_norm(value))


def _digits(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # el Excel guarda documentos y CAE como números
    return re.sub(r'\D', '', str(value if value is not None else ''))[:20] or None


def _cell(row, columns, key):
    position = columns.get(key)
    return row[position] if position is not None and position < len(row) else None


def parse_row(row, columns):
    total = abs(_amount(_cell(row, columns, 'total')))  # las notas de crédito restan por su tipo, no por el signo
    currency = _norm(_cell(row, columns, 'currency'))
    if currency not in LOCAL_CURRENCY and not currency.startswith('pes'):
        rate = _amount(_cell(row, columns, 'rate')) if _cell(row, columns, 'rate') not in (None, '') else None
        if not rate:
            raise _RowError(f'comprobante en {currency.upper()} sin tipo de cambio')
        total *= rate
    return {'voucher_date': _date(_cell(row, columns, 'date')),
            'voucher_type': _voucher_type(_cell(row, columns, 'type')),
            'point_of_sale': _int(_cell(row, columns, 'pos'), 'punto de venta'),
            'number': _int(_cell(row, columns, 'number'), 'número'),
            'total': money(total),
            'doc_type': _doc_type(_cell(row, columns, 'doc_type')),
            'doc_number': _digits(_cell(row, columns, 'doc_number')),
            'cae': _digits(_cell(row, columns, 'cae'))}


# Importación --------------------------------------------------------------------------------------------------

def import_file(emitter, user, content, filename=''):
    """Guarda los comprobantes del archivo para la razón social. Hace commit. Devuelve el resumen."""
    if not content:
        raise bad_request('El archivo está vacío')
    if len(content) > MAX_BYTES:
        raise bad_request('El archivo supera los 10 MB: descargá un período más corto')
    if not emitter.cuit:
        raise bad_request('Cargá el CUIT de la razón social antes de importar')
    rows = read_rows(content, filename)
    header_index, columns = _find_header(rows)
    mentioned = _cuits_mentioned([filename] + [c for r in rows[:header_index] for c in r])
    if mentioned and emitter.cuit not in mentioned:
        raise bad_request(f'El archivo es del CUIT {", ".join(sorted(mentioned))} y {emitter.display_name} tiene el '
                          f'CUIT {emitter.cuit}: elegí la razón social correcta')

    parsed, skipped = [], []
    for line, row in enumerate(rows[header_index + 1:], start=header_index + 2):
        if not any(str(cell or '').strip() for cell in row):
            continue
        try:
            parsed.append(parse_row(row, columns))
        except _RowError as exc:
            skipped.append({'line': line, 'reason': str(exc)})
    if not parsed:
        raise bad_request('El archivo no tiene comprobantes que se puedan leer'
                          + (f' (fila {skipped[0]["line"]}: {skipped[0]["reason"]})' if skipped else ''))

    existing = {(v.point_of_sale, v.voucher_type, v.number): v for v in ArcaVoucher.query.filter_by(
        emitter_id=emitter.id, environment=ENVIRONMENT)}
    galia = {(i.point_of_sale, i.voucher_type, i.number) for i in Invoice.query.filter_by(
        emitter_id=emitter.id, environment=ENVIRONMENT, status='authorized').with_entities(
        Invoice.point_of_sale, Invoice.voucher_type, Invoice.number)}
    inserted = updated = unchanged = 0
    seen = set()
    for item in parsed:
        key = (item['point_of_sale'], item['voucher_type'], item['number'])
        if key in seen:
            continue  # repetido en el mismo archivo
        seen.add(key)
        voucher = existing.get(key)
        if voucher is None:
            db.session.add(ArcaVoucher(emitter_id=emitter.id, environment=ENVIRONMENT, from_galia=key in galia,
                                       loaded_from='csv', fetched_at=now(), **item))
            inserted += 1
        elif voucher.total != item['total'] or voucher.voucher_date != item['voucher_date']:
            voucher.total, voucher.voucher_date = item['total'], item['voucher_date']
            voucher.cae = item['cae'] or voucher.cae
            voucher.fetched_at = now()
            updated += 1
        else:
            unchanged += 1
    dates = [item['voucher_date'] for item in parsed]
    record = ArcaImport(emitter_id=emitter.id, filename=(filename or '')[:200] or None, date_from=min(dates),
                        date_to=max(dates), rows=len(seen), inserted=inserted, updated=updated,
                        created_by=user.id, created_at=now())
    db.session.add(record)
    db.session.commit()
    return {**record.to_dict(), 'unchanged': unchanged, 'skipped': len(skipped),
            'skipped_rows': skipped[:MAX_SKIPPED_LISTED]}


def last_import(emitter):
    record = ArcaImport.query.filter_by(emitter_id=emitter.id).order_by(ArcaImport.id.desc()).first()
    return record.to_dict() if record else None
