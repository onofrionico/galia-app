"""Trae de ARCA los comprobantes autorizados de cada razón social: la fuente de verdad de lo facturado.

Se corre a mano (botón "Sincronizar con ARCA"). El web service solo lista los puntos de venta de web services:
lo emitido desde Comprobantes en línea o la app Facturador puede no aparecer. Para tener todo con seguridad se
importa el archivo de "Mis Comprobantes" (arca_import).

Recorre todos los puntos de venta del CUIT habilitados para web services (FEParamGetPtosVenta), no solo el de
Galia: así entra lo que facturan MercadoPago, un posnet u otro sistema con el mismo CUIT. Para cada punto de
venta y tipo de comprobante pide el último número autorizado y baja los que faltan con FECompConsultar (uno por
consulta). Lo que emitió Galia ya lo tenemos con su CAE y no se vuelve a consultar.

Se baja desde el inicio del período de recategorización anterior al actual (lo que hace falta para el tope y el
corte anterior). La primera vez busca ese punto de partida por búsqueda binaria: ARCA numera en orden y con
fechas que no retroceden. Cada corrida tiene un tope de tiempo y de consultas y sigue donde quedó la siguiente.
"""
import logging
import time

from app.extensions import db
from app.models import ArcaSyncCursor, ArcaVoucher, Invoice
from app.services.fiscal import arca, billing
from app.services.fiscal.arca import ArcaRejected, ArcaUnavailable
from app.services.pos.common import now
from app.utils.timezone_utils import get_current_date_argentina

logger = logging.getLogger(__name__)
# Facturas, notas de débito y de crédito A, B y C.
VOUCHER_TYPES = (11, 12, 13, 6, 7, 8, 1, 2, 3)
COMMIT_EVERY = 50


def horizon(today=None):
    """Desde qué fecha se bajan comprobantes: el inicio del período anterior al actual."""
    return billing.Period.containing(today or get_current_date_argentina()).previous.start


def _local(emitter, pos, voucher_type, number):
    return Invoice.query.filter_by(emitter_id=emitter.id, environment=emitter.environment, point_of_sale=pos,
                                   voucher_type=voucher_type, number=number, status='authorized').first()


def _exists(emitter, environment, pos, voucher_type, number):
    return db.session.query(ArcaVoucher.id).filter_by(
        emitter_id=emitter.id, environment=environment, point_of_sale=pos, voucher_type=voucher_type,
        number=number).first() is not None


def _from_invoice(invoice):
    return ArcaVoucher(emitter_id=invoice.emitter_id, environment=invoice.environment,
                       point_of_sale=invoice.point_of_sale, voucher_type=invoice.voucher_type, number=invoice.number,
                       voucher_date=invoice.voucher_date, total=invoice.total, doc_type=invoice.receiver_doc_type,
                       doc_number=invoice.receiver_doc_number, cae=invoice.cae, from_galia=True,
                       loaded_from='galia', fetched_at=now())


def record_galia_invoice(invoice):
    """Suma a los comprobantes de ARCA uno que Galia acaba de autorizar, para que el resumen lo vea sin esperar
    a la próxima sincronización. Nunca rompe la facturación. No hace commit."""
    try:
        with db.session.begin_nested():
            if not _exists(invoice.emitter, invoice.environment, invoice.point_of_sale, invoice.voucher_type,
                           invoice.number):
                db.session.add(_from_invoice(invoice))
    except Exception:
        logger.exception('No se pudo registrar %s entre los comprobantes de ARCA', invoice.label)


class _Budget:
    def __init__(self, seconds, queries):
        self.deadline = time.monotonic() + seconds if seconds else None
        self.queries_left = queries

    def spend(self):
        if self.queries_left is not None:
            self.queries_left -= 1

    @property
    def exhausted(self):
        return ((self.deadline is not None and time.monotonic() > self.deadline)
                or (self.queries_left is not None and self.queries_left <= 0))


def _date_of(gateway, emitter, pos, voucher_type, number, budget):
    invoice = _local(emitter, pos, voucher_type, number)
    if invoice is not None:
        return invoice.voucher_date
    budget.spend()
    found = gateway.query(voucher_type, pos, number)
    return found['date'] if found else None


def _first_since(gateway, emitter, pos, voucher_type, last, since, budget):
    """Primer número con fecha >= `since` (last + 1 si no hay ninguno)."""
    low, high = 1, last + 1
    while low < high:
        middle = (low + high) // 2
        day = _date_of(gateway, emitter, pos, voucher_type, middle, budget)
        if day is None or day < since:
            low = middle + 1
        else:
            high = middle
    return low


def _sync_cursor(gateway, emitter, pos, voucher_type, since, budget, stats):
    environment = emitter.environment
    cursor = ArcaSyncCursor.query.filter_by(emitter_id=emitter.id, environment=environment, point_of_sale=pos,
                                            voucher_type=voucher_type).first()
    last = gateway.last_authorized(pos, voucher_type)
    if cursor is None:
        if budget.exhausted:  # el punto de partida se busca en la próxima corrida
            stats['pending'] += last
            return
        start = _first_since(gateway, emitter, pos, voucher_type, last, since, budget) if last else 1
        cursor = ArcaSyncCursor(emitter_id=emitter.id, environment=environment, point_of_sale=pos,
                                voucher_type=voucher_type, synced_number=start - 1, since=since)
        db.session.add(cursor)
    cursor.last_number = last
    cursor.updated_at = now()
    pending_commit = 0
    while cursor.synced_number < last:
        if budget.exhausted:
            break
        number = cursor.synced_number + 1
        if not _exists(emitter, environment, pos, voucher_type, number):
            invoice = _local(emitter, pos, voucher_type, number)
            if invoice is not None:
                db.session.add(_from_invoice(invoice))
                stats['from_galia'] += 1
            else:
                budget.spend()
                found = gateway.query(voucher_type, pos, number)
                if found is not None and found['date'] is not None:
                    db.session.add(ArcaVoucher(
                        emitter_id=emitter.id, environment=environment, point_of_sale=pos,
                        voucher_type=voucher_type, number=number, voucher_date=found['date'], total=found['total'],
                        doc_type=found['doc_type'], doc_number=found['doc_number'], cae=found['cae'],
                        from_galia=False, loaded_from='ws', fetched_at=now()))
                    stats['fetched'] += 1
        cursor.synced_number = number
        pending_commit += 1
        if pending_commit >= COMMIT_EVERY:
            db.session.commit()  # lo bajado queda guardado aunque la corrida se corte
            pending_commit = 0
    db.session.commit()
    stats['pending'] += max(0, last - cursor.synced_number)


def sync_emitter(emitter, gateway=None, seconds=20, max_queries=None, today=None):
    """Trae lo que falte de ARCA para la razón social, hasta `seconds` o `max_queries` consultas. Hace commit.

    Devuelve {'emitter_id', 'points_of_sale', 'fetched', 'from_galia', 'pending', 'complete', 'error'}."""
    stats = {'emitter_id': emitter.id, 'points_of_sale': [], 'fetched': 0, 'from_galia': 0, 'pending': 0,
             'complete': False, 'error': None}
    budget = _Budget(seconds, max_queries)
    since = horizon(today)
    try:
        if not emitter.cuit:
            raise ArcaRejected([{'code': 'config', 'msg': 'falta el CUIT'}])
        gateway = gateway or arca.get_gateway(emitter)
        points = {p['number'] for p in gateway.points_of_sale()}
        if emitter.point_of_sale:
            points.add(emitter.point_of_sale)
        stats['points_of_sale'] = sorted(points)
        for pos in stats['points_of_sale']:
            for voucher_type in VOUCHER_TYPES:
                _sync_cursor(gateway, emitter, pos, voucher_type, since, budget, stats)
    except (ArcaUnavailable, ArcaRejected) as exc:
        db.session.rollback()
        message = exc.errors[0]['msg'] if isinstance(exc, ArcaRejected) and exc.errors else str(exc)
        stats['error'] = f'ARCA: {message}'[:500]
        logger.warning('Sincronización con ARCA de %s cortada: %s', emitter.id, exc)
    except Exception as exc:  # p. ej. falta configurar el certificado (PosError)
        db.session.rollback()
        stats['error'] = (getattr(exc, 'message', None) or 'Error inesperado al sincronizar con ARCA')[:500]
        logger.exception('Sincronización con ARCA de %s cortada', emitter.id)
    stats['complete'] = stats['error'] is None and stats['pending'] == 0
    emitter.arca_sync_error = stats['error']
    if stats['complete']:
        emitter.arca_synced_at = now()
    db.session.commit()
    return stats

