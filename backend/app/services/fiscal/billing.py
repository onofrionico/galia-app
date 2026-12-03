"""Cuánto factura cada razón social: totales por mes, avance contra el límite anual y avisos.

Se cuentan los comprobantes autorizados del entorno activo de cada razón social (las notas de crédito restan),
por fecha de comprobante y año calendario.
"""
import calendar
import logging
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import case, extract, func

from app.extensions import db
from app.models import Invoice, Notification, User
from app.services.fiscal import settings as fiscal_settings
from app.services.pos.pricing import ZERO, money
from app.utils.timezone_utils import get_current_date_argentina

logger = logging.getLogger(__name__)
LEVELS = {None: 0, 'warning': 1, 'exceeded': 2}
NOTIFICATION_TYPE = 'fiscal_limit'


def _pesos(value):
    return f'${Decimal(value):,.0f}'.replace(',', '.')


def _pct(part, whole):
    text = f'{part / whole * 100:.1f}'.removesuffix('.0').replace('.', ',')
    return f'{text}%'


def _pesos_round(value):
    return Decimal(value).quantize(Decimal('1'))


def _signed_total():
    """Facturas suman, notas de crédito restan."""
    return func.sum(case((Invoice.kind == 'credit_note', -Invoice.total), else_=Invoice.total))


def _authorized(emitter):
    return Invoice.query.filter(Invoice.emitter_id == emitter.id, Invoice.environment == emitter.environment,
                                Invoice.status == 'authorized')


def monthly_totals(emitter, year):
    """{mes: {'invoiced', 'credited'}} del año."""
    rows = (_authorized(emitter)
            .filter(Invoice.voucher_date >= date(year, 1, 1), Invoice.voucher_date <= date(year, 12, 31))
            .with_entities(extract('month', Invoice.voucher_date), Invoice.kind, func.sum(Invoice.total))
            .group_by(extract('month', Invoice.voucher_date), Invoice.kind).all())
    months = {m: {'invoiced': ZERO, 'credited': ZERO} for m in range(1, 13)}
    for month, kind, total in rows:
        key = 'credited' if kind == 'credit_note' else 'invoiced'
        months[int(month)][key] = money(total or ZERO)
    return months


def total_between(emitter, start, end):
    total = _authorized(emitter).filter(Invoice.voucher_date >= start, Invoice.voucher_date <= end) \
        .with_entities(_signed_total()).scalar()
    return money(total or ZERO)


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


def _alerts(emitter, status, total, limit, projection, monthly_budget, month_net):
    name = emitter.display_name
    alerts = []
    if status == 'exceeded':
        alerts.append({'level': 'danger',
                       'message': f'{name} superó el límite anual: facturó {_pesos(total)} de {_pesos(limit)} '
                                  f'(se pasó por {_pesos(total - limit)}).'})
    elif status == 'warning':
        alerts.append({'level': 'warning',
                       'message': f'{name} ya facturó el {_pct(total, limit)} del límite anual: quedan '
                                  f'{_pesos(limit - total)}.'})
    elif status == 'projected_over':
        alerts.append({'level': 'warning',
                       'message': f'Al ritmo actual {name} cerraría el año en {_pesos(projection)}, por encima '
                                  f'del límite de {_pesos(limit)}.'})
    if monthly_budget is not None and month_net > monthly_budget and status != 'exceeded':
        alerts.append({'level': 'info',
                       'message': f'Este mes {name} lleva {_pesos(month_net)}: más que los {_pesos(monthly_budget)} '
                                  'por mes que le quedan para no pasarse.'})
    return alerts


def summary(emitter, year=None, today=None):
    """Facturación del año de una razón social contra su límite."""
    today = today or get_current_date_argentina()
    year = year or today.year
    months = monthly_totals(emitter, year)
    month_rows = [{'month': m, 'invoiced': f'{v["invoiced"]:.2f}', 'credited': f'{v["credited"]:.2f}',
                   'net': f'{v["invoiced"] - v["credited"]:.2f}'} for m, v in months.items()]
    total = money(sum((v['invoiced'] - v['credited'] for v in months.values()), ZERO))
    days_in_year = 366 if calendar.isleap(year) else 365
    if year == today.year:
        elapsed_days = (today - date(year, 1, 1)).days + 1
        months_left = 12 - today.month + 1  # el mes en curso todavía cuenta
        month_net = months[today.month]['invoiced'] - months[today.month]['credited']
    elif year < today.year:
        elapsed_days, months_left, month_net = days_in_year, 0, ZERO
    else:
        elapsed_days, months_left, month_net = 0, 12, ZERO
    projection = None
    if elapsed_days and year == today.year:
        projection = _pesos_round(total / elapsed_days * days_in_year)
    if year < today.year:
        projection = total
    limit = Decimal(emitter.annual_limit) if emitter.annual_limit is not None else None
    remaining = monthly_budget = used_pct = None
    if limit is not None:
        remaining = money(limit - total)
        used_pct = float(round(total / limit * 100, 1)) if limit else None
        if months_left:
            # Cuánto se puede facturar por mes de acá a fin de año sin pasarse (el mes en curso arranca de cero
            # en la cuenta: lo ya facturado este mes está dentro del total).
            already_this_month = month_net if year == today.year else ZERO
            monthly_budget = money(max(remaining + already_this_month, ZERO) / months_left)
    status = _status(total, limit, emitter.limit_warning_pct, projection)
    rolling_start = today - timedelta(days=364)
    return {
        'emitter_id': emitter.id, 'name': emitter.display_name, 'business_name': emitter.business_name,
        'cuit': emitter.cuit, 'environment': emitter.environment, 'is_default': emitter.is_default,
        'is_active': emitter.is_active, 'year': year, 'total': f'{total:.2f}',
        'annual_limit': f'{limit:.2f}' if limit is not None else None,
        'limit_warning_pct': emitter.limit_warning_pct, 'used_pct': used_pct,
        'remaining': f'{remaining:.2f}' if remaining is not None else None,
        'months_left': months_left,
        'monthly_budget': f'{monthly_budget:.2f}' if monthly_budget is not None else None,
        'monthly_average': (f'{_pesos_round(total / elapsed_days * days_in_year / 12):.2f}'
                            if elapsed_days else '0.00'),
        'current_month': f'{month_net:.2f}',
        'projection': f'{projection:.2f}' if projection is not None else None,
        'last_12_months': f'{total_between(emitter, rolling_start, today):.2f}',
        'status': status,
        'alerts': _alerts(emitter, status, total, limit, projection, monthly_budget, month_net),
        'months': month_rows,
    }


def overview(year=None):
    emitters = [e for e in fiscal_settings.list_emitters() if e.is_active or _authorized(e).first()]
    items = [summary(e, year) for e in emitters]
    total = money(sum((Decimal(i['total']) for i in items if i['environment'] == 'produccion'), ZERO))
    return {'year': year or get_current_date_argentina().year, 'emitters': items,
            'total_produccion': f'{total:.2f}'}


def limit_alert(emitter):
    """El aviso más importante de la razón social este año (para mostrar al facturar), o None."""
    if emitter is None or emitter.annual_limit is None:
        return None
    data = summary(emitter)
    alerts = [a for a in data['alerts'] if a['level'] in ('danger', 'warning')]
    return alerts[0] if alerts else None


def notify_limits(emitter):
    """Avisa a los administradores la primera vez en el año que la razón social pasa el % de aviso o el límite.
    Nunca rompe la facturación: los errores solo se registran. Hace commit."""
    try:
        if emitter.annual_limit is None or emitter.environment != 'produccion':
            return None
        data = summary(emitter)
        level = data['status'] if data['status'] in ('warning', 'exceeded') else None
        year = data['year']
        sent = emitter.limit_alert_level if emitter.limit_alert_year == year else None
        if LEVELS[level] <= LEVELS[sent]:
            return None
        title = (f'{emitter.display_name}: límite anual superado' if level == 'exceeded'
                 else f'{emitter.display_name}: cerca del límite anual')
        message = data['alerts'][0]['message']
        if data['monthly_budget'] is not None and level == 'warning':
            message += f' Para no pasarte, facturá como mucho {_pesos(data["monthly_budget"])} por mes.'
        for admin in User.query.filter_by(role='admin', is_active=True):
            db.session.add(Notification(user_id=admin.id, title=title, message=message, type=NOTIFICATION_TYPE))
        emitter.limit_alert_level = level
        emitter.limit_alert_year = year
        db.session.commit()
        return level
    except Exception:
        db.session.rollback()
        logger.exception('No se pudo avisar el límite de facturación de %s', emitter.id)
        return None
