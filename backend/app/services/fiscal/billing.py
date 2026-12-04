"""Cuánto factura cada razón social: totales por mes, avance contra el tope y avisos.

El tope se controla como en la recategorización del monotributo: hay dos cortes por año y en cada uno se mira
lo facturado en los 12 meses anteriores.
  - Corte de junio: de julio del año anterior a junio.
  - Corte de diciembre: de enero a diciembre.
El período "actual" es el que termina en el próximo corte (de enero a junio, el de julio–junio; de julio a
diciembre, el de enero–diciembre).

La fuente de verdad es ARCA: se cuentan los comprobantes que trae arca_sync (de todos los puntos de venta del
CUIT, también los que emiten otros sistemas), por fecha de comprobante; las notas de crédito restan. Mientras una
razón social no se sincronizó nunca, se usan solo los comprobantes emitidos desde Galia y se avisa.
"""
import logging
import re
from datetime import date
from decimal import Decimal

from sqlalchemy import extract, func

from app.extensions import db
from app.models import ArcaImport, ArcaSyncCursor, ArcaVoucher, Invoice, Notification, User
from app.models.fiscal import ARCA_SIGNS
from app.services.fiscal import settings as fiscal_settings
from app.services.pos.errors import bad_request
from app.services.pos.pricing import ZERO, money
from app.utils.timezone_utils import get_current_date_argentina

logger = logging.getLogger(__name__)
LEVELS = {None: 0, 'warning': 1, 'exceeded': 2}
NOTIFICATION_TYPE = 'fiscal_limit'
MONTH_NAMES = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')
PERIOD_CHOICES = 6  # períodos que se ofrecen para consultar: el actual y los 5 anteriores


def _pesos(value):
    return f'${Decimal(value):,.0f}'.replace(',', '.')


def _pct(part, whole):
    text = f'{part / whole * 100:.1f}'.removesuffix('.0').replace('.', ',')
    return f'{text}%'


def _pesos_round(value):
    return Decimal(value).quantize(Decimal('1'))


# Períodos de recategorización ---------------------------------------------------------------------------------

class Period:
    """12 meses que terminan en un corte (junio o diciembre de `year`)."""

    def __init__(self, year, cut_month):
        if cut_month not in (6, 12):
            raise ValueError('El corte es en junio o en diciembre')
        self.year, self.cut_month = year, cut_month
        self.start = date(year - 1, 7, 1) if cut_month == 6 else date(year, 1, 1)
        self.end = date(year, 6, 30) if cut_month == 6 else date(year, 12, 31)

    @classmethod
    def containing(cls, day):
        """El período que termina en el próximo corte (o en el de este mes)."""
        return cls(day.year, 6 if day.month <= 6 else 12)

    @classmethod
    def parse(cls, key):
        match = re.fullmatch(r'(\d{4})-(06|12)', key or '')
        if not match or not 2000 <= int(match.group(1)) <= 2100:
            raise bad_request('El período es inválido: tiene que ser AAAA-06 o AAAA-12')
        return cls(int(match.group(1)), int(match.group(2)))

    @property
    def key(self):
        return f'{self.year}-{self.cut_month:02d}'

    @property
    def previous(self):
        return Period(self.year, 6) if self.cut_month == 12 else Period(self.year - 1, 12)

    def months(self):
        """[(año, mes)] de los 12 meses, en orden."""
        year, month = self.start.year, self.start.month
        result = []
        for _ in range(12):
            result.append((year, month))
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        return result

    @property
    def cut(self):
        return f'{MONTH_NAMES[self.cut_month - 1]} {self.year}'

    @property
    def label(self):
        return (f'{MONTH_NAMES[self.start.month - 1]} {self.start.year} – {MONTH_NAMES[self.end.month - 1]} '
                f'{self.end.year} (corte {self.cut})')

    def to_dict(self):
        return {'key': self.key, 'label': self.label, 'start': self.start.isoformat(), 'end': self.end.isoformat(),
                'cut': self.cut}


def period_choices(today=None):
    period = Period.containing(today or get_current_date_argentina())
    choices = []
    for _ in range(PERIOD_CHOICES):
        choices.append(period.to_dict())
        period = period.previous
    return choices


# Totales ------------------------------------------------------------------------------------------------------

def _authorized(emitter):
    return Invoice.query.filter(Invoice.emitter_id == emitter.id, Invoice.environment == emitter.environment,
                                Invoice.status == 'authorized')


def _imported(emitter):
    return ArcaImport.query.filter_by(emitter_id=emitter.id).first() is not None


def arca_environment(emitter):
    """Entorno de los comprobantes de ARCA a mirar: el archivo de "Mis Comprobantes" es siempre producción, así
    que con una importación se mira producción aunque la razón social esté probando en homologación."""
    return 'produccion' if emitter.environment == 'produccion' or _imported(emitter) else emitter.environment


def source_for(emitter):
    """'arca' si ya se trajeron comprobantes de ARCA (sincronización o archivo importado), si no 'galia'."""
    environment = arca_environment(emitter)
    started = ArcaSyncCursor.query.filter_by(emitter_id=emitter.id, environment=environment).first()
    return 'arca' if started is not None or _imported(emitter) else 'galia'


def _empty():
    return {'invoiced': ZERO, 'credited': ZERO, 'others': ZERO}


def _galia_monthly(emitter, start, end):
    year, month = extract('year', Invoice.voucher_date), extract('month', Invoice.voucher_date)
    rows = (_authorized(emitter).filter(Invoice.voucher_date >= start, Invoice.voucher_date <= end)
            .with_entities(year, month, Invoice.kind, func.sum(Invoice.total))
            .group_by(year, month, Invoice.kind).all())
    totals = {}
    for row_year, row_month, kind, total in rows:
        entry = totals.setdefault((int(row_year), int(row_month)), _empty())
        entry['credited' if kind == 'credit_note' else 'invoiced'] += money(total or ZERO)
    return totals


def _arca_monthly(emitter, start, end):
    year, month = extract('year', ArcaVoucher.voucher_date), extract('month', ArcaVoucher.voucher_date)
    rows = (ArcaVoucher.query
            .filter(ArcaVoucher.emitter_id == emitter.id, ArcaVoucher.environment == arca_environment(emitter),
                    ArcaVoucher.voucher_date >= start, ArcaVoucher.voucher_date <= end)
            .with_entities(year, month, ArcaVoucher.voucher_type, ArcaVoucher.from_galia, func.sum(ArcaVoucher.total))
            .group_by(year, month, ArcaVoucher.voucher_type, ArcaVoucher.from_galia).all())
    totals = {}
    for row_year, row_month, voucher_type, from_galia, total in rows:
        entry = totals.setdefault((int(row_year), int(row_month)), _empty())
        amount = money(total or ZERO)
        sign = ARCA_SIGNS.get(voucher_type, 1)
        entry['credited' if sign < 0 else 'invoiced'] += amount
        if not from_galia:
            entry['others'] += amount * sign
    return totals


def monthly_totals(emitter, start, end, source=None):
    """{(año, mes): {'invoiced', 'credited', 'others'}} entre `start` y `end` (fechas inclusive). 'others':
    neto de lo que facturaron otros sistemas con el mismo CUIT (solo con fuente ARCA)."""
    source = source or source_for(emitter)
    return (_arca_monthly if source == 'arca' else _galia_monthly)(emitter, start, end)


def total_between(emitter, start, end, source=None):
    totals = monthly_totals(emitter, start, end, source)
    return money(sum((v['invoiced'] - v['credited'] for v in totals.values()), ZERO))


def _status(total, limit, warning_pct, projection):
    if limit is None:
        return 'no_limit'
    if total > limit:
        return 'exceeded'
    if total >= limit * Decimal(warning_pct) / 100:
        return 'warning'
    if projection is not None and projection > limit:
        return 'projected_over'
    return 'ok'


def _alerts(emitter, period, status, total, limit, projection, monthly_budget, month_net):
    name, cut = emitter.display_name, period.cut
    alerts = []
    if status == 'exceeded':
        alerts.append({'level': 'danger',
                       'message': f'{name} superó el tope para el corte de {cut}: facturó {_pesos(total)} de '
                                  f'{_pesos(limit)} (se pasó por {_pesos(total - limit)}).'})
    elif status == 'warning':
        alerts.append({'level': 'warning',
                       'message': f'{name} ya facturó el {_pct(total, limit)} del tope para el corte de {cut}: '
                                  f'quedan {_pesos(limit - total)}.'})
    elif status == 'projected_over':
        alerts.append({'level': 'warning',
                       'message': f'Al ritmo actual {name} llegaría al corte de {cut} con {_pesos(projection)}, '
                                  f'por encima del tope de {_pesos(limit)}.'})
    if monthly_budget is not None and month_net > monthly_budget and status != 'exceeded':
        alerts.append({'level': 'info',
                       'message': f'Este mes {name} lleva {_pesos(month_net)}: más que los {_pesos(monthly_budget)} '
                                  f'por mes que le quedan hasta el corte de {cut} para no pasarse.'})
    return alerts


def summary(emitter, period=None, today=None):
    """Facturación de una razón social en un período de recategorización, contra su tope."""
    today = today or get_current_date_argentina()
    period = period or Period.containing(today)
    source = source_for(emitter)
    totals = monthly_totals(emitter, period.start, period.end, source)
    months = []
    for year, month in period.months():
        values = totals.get((year, month), _empty())
        months.append({'year': year, 'month': month, 'invoiced': f'{values["invoiced"]:.2f}',
                       'credited': f'{values["credited"]:.2f}',
                       'net': f'{values["invoiced"] - values["credited"]:.2f}',
                       'other_systems': f'{values["others"]:.2f}'})
    total = money(sum((Decimal(m['net']) for m in months), ZERO))
    period_days = (period.end - period.start).days + 1
    in_progress = period.start <= today <= period.end
    month_net = ZERO
    if in_progress:
        elapsed_days = (today - period.start).days + 1
        months_left = (period.end.year - today.year) * 12 + period.end.month - today.month + 1  # incluye este
        current = totals.get((today.year, today.month), _empty())
        month_net = current['invoiced'] - current['credited']
        projection = _pesos_round(total / elapsed_days * period_days)
    elif today > period.end:
        elapsed_days, months_left, projection = period_days, 0, total
    else:
        elapsed_days, months_left, projection = 0, 12, None
    limit = Decimal(emitter.annual_limit) if emitter.annual_limit is not None else None
    remaining = monthly_budget = used_pct = None
    if limit is not None:
        remaining = money(limit - total)
        used_pct = float(round(total / limit * 100, 1)) if limit else None
        if months_left:
            # Cuánto se puede facturar por mes de acá al corte sin pasarse: lo que queda más lo ya facturado este
            # mes, repartido entre los meses que faltan (este incluido).
            monthly_budget = money(max(remaining + month_net, ZERO) / months_left)
    status = _status(total, limit, emitter.limit_warning_pct, projection)
    previous = period.previous
    previous_total = total_between(emitter, previous.start, previous.end, source)
    sync = _sync_status(emitter, source)
    other_systems = money(sum((v['others'] for v in totals.values()), ZERO))
    return {
        'emitter_id': emitter.id, 'name': emitter.display_name, 'business_name': emitter.business_name,
        'cuit': emitter.cuit, 'environment': emitter.environment, 'is_default': emitter.is_default,
        'is_active': emitter.is_active, 'period': period.to_dict(), 'in_progress': in_progress,
        'source': source, 'sync': sync, 'other_systems_total': f'{other_systems:.2f}',
        # Con fuente ARCA, si el período empieza antes de lo que se trajo, el total puede quedar corto.
        'covers_period': source == 'arca' and sync['since'] is not None and sync['since'] <= period.start.isoformat(),
        'total': f'{total:.2f}', 'annual_limit': f'{limit:.2f}' if limit is not None else None,
        'limit_warning_pct': emitter.limit_warning_pct, 'used_pct': used_pct,
        'remaining': f'{remaining:.2f}' if remaining is not None else None,
        'months_left': months_left,
        'monthly_budget': f'{monthly_budget:.2f}' if monthly_budget is not None else None,
        'monthly_average': (f'{_pesos_round(total / elapsed_days * period_days / 12):.2f}'
                            if elapsed_days else '0.00'),
        'current_month': f'{month_net:.2f}',
        'projection': f'{projection:.2f}' if projection is not None else None,
        'previous': {**previous.to_dict(), 'total': f'{previous_total:.2f}',
                     'exceeded': limit is not None and previous_total > limit},
        'status': status,
        'alerts': _alerts(emitter, period, status, total, limit, projection, monthly_budget, month_net),
        'months': months,
    }


def _sync_status(emitter, source):
    """Estado de lo traído de ARCA. 'since': desde cuándo hay datos (sincronización o archivo importado)."""
    cursors, imports = [], []
    if source == 'arca':
        cursors = ArcaSyncCursor.query.filter_by(emitter_id=emitter.id, environment=arca_environment(emitter)).all()
        imports = ArcaImport.query.filter_by(emitter_id=emitter.id).order_by(ArcaImport.id).all()
    starts = [max(c.since for c in cursors)] if cursors else []
    # Un archivo de "Mis Comprobantes" se baja por mes: cuenta desde el principio del mes de su primer comprobante.
    starts += [i.date_from.replace(day=1) for i in imports if i.date_from]
    return {'pending': sum(max(0, c.last_number - c.synced_number) for c in cursors),
            'since': min(starts).isoformat() if starts else None,
            'synced_at': emitter.arca_synced_at.isoformat() if emitter.arca_synced_at else None,
            'error': emitter.arca_sync_error,
            'last_import': imports[-1].to_dict() if imports else None}


def overview(period_key=None):
    period = Period.parse(period_key) if period_key else Period.containing(get_current_date_argentina())
    emitters = [e for e in fiscal_settings.list_emitters() if e.is_active or _authorized(e).first()]
    items = [summary(e, period) for e in emitters]
    total = money(sum((Decimal(i['total']) for i in items if i['environment'] == 'produccion'), ZERO))
    return {'period': period.to_dict(), 'periods': period_choices(), 'emitters': items,
            'total_produccion': f'{total:.2f}'}


def limit_alert(emitter):
    """El aviso más importante de la razón social en el período actual (para mostrar al facturar), o None."""
    if emitter is None or emitter.annual_limit is None:
        return None
    alerts = [a for a in summary(emitter)['alerts'] if a['level'] in ('danger', 'warning')]
    return alerts[0] if alerts else None


def notify_limits(emitter):
    """Avisa a los administradores la primera vez en el período que la razón social pasa el % de aviso o el
    tope. Nunca rompe la facturación: los errores solo se registran. Hace commit."""
    try:
        if emitter.annual_limit is None or emitter.environment != 'produccion':
            return None
        data = summary(emitter)
        level = data['status'] if data['status'] in ('warning', 'exceeded') else None
        period = data['period']['key']
        sent = emitter.limit_alert_level if emitter.limit_alert_period == period else None
        if LEVELS[level] <= LEVELS[sent]:
            return None
        cut = data['period']['cut']
        title = (f'{emitter.display_name}: superó el tope (corte {cut})' if level == 'exceeded'
                 else f'{emitter.display_name}: cerca del tope (corte {cut})')
        message = data['alerts'][0]['message']
        if data['monthly_budget'] is not None and level == 'warning':
            message += (f' Para no pasarte, facturá como mucho {_pesos(data["monthly_budget"])} por mes hasta '
                        'el corte.')
        for admin in User.query.filter_by(role='admin', is_active=True):
            db.session.add(Notification(user_id=admin.id, title=title, message=message, type=NOTIFICATION_TYPE))
        emitter.limit_alert_level = level
        emitter.limit_alert_period = period
        db.session.commit()
        return level
    except Exception:
        db.session.rollback()
        logger.exception('No se pudo avisar el tope de facturación de %s', emitter.id)
        return None
