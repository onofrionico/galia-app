"""Caja del evento: lo que rindió una cena, separado de las finanzas mensuales del café.

Una venta cerrada del POS es de la cena si es del mismo día comercial (el de su apertura, con el corte de las
6 de la mañana: una mesa abierta a la 1 es de la cena de la noche anterior) y tiene el producto de la cena
(`DinnerEvent.product_id`) o una seña de esa cena aplicada. Esas ventas quedan marcadas en `sales.dinner_event_id`
y los reportes mensuales (`routes/reports.py`) las dejan afuera. La caja del día (arqueo) no cambia: lo que se cobra
esa noche entra al cajón como siempre.
"""
from datetime import datetime, time, timedelta
from decimal import Decimal

import pytz

from app.extensions import db
from app.models import Product, Sale
from app.models.dinner import DinnerEvent, DinnerReservation
from app.models.pos import PosSale
from app.services.pos.common import active_payments
from app.utils.timezone_utils import ARGENTINA_TZ, BUSINESS_DAY_CUTOFF_HOUR, business_date

ZERO = Decimal('0')


def _money(value):
    return float(value or ZERO)


def sale_day(sale):
    """Día comercial de una venta del POS: el de su apertura con el corte de las 6.

    `PosSale.business_date` es el día calendario y cambia a medianoche, así que no sirve para una cena que sigue
    después de las 12.
    """
    return business_date(sale.opened_at)


def _day_window_utc(day):
    """Desde y hasta (UTC, sin zona) de las ventas abiertas en el día comercial `day`."""
    start = ARGENTINA_TZ.localize(datetime.combine(day, time(BUSINESS_DAY_CUTOFF_HOUR)))
    start = start.astimezone(pytz.utc).replace(tzinfo=None)
    return start, start + timedelta(days=1)


def _applied_payment_ids(event):
    rows = db.session.query(DinnerReservation.applied_payment_id).filter(
        DinnerReservation.event_id == event.id, DinnerReservation.applied_payment_id.isnot(None))
    return {row[0] for row in rows}


def belongs(sale, event, applied_ids=None):
    """¿La venta del POS es de esta cena?"""
    if sale.is_practice or sale_day(sale) != event.event_date:
        return False
    applied = _applied_payment_ids(event) if applied_ids is None else applied_ids
    if any(p.id in applied for p in active_payments(sale)):
        return True
    if event.product_id is None:
        return False
    return any(item.status != 'cancelled' and item.variant is not None and item.variant.product_id == event.product_id
               for item in sale.items)


def event_for_sale(sale):
    for event in DinnerEvent.query.filter_by(event_date=sale_day(sale)).order_by(DinnerEvent.id):
        if belongs(sale, event):
            return event
    return None


def tag(sale, row):
    """Marca la fila proyectada en `sales` si la venta es de una cena. No hace commit."""
    event = event_for_sale(sale)
    row.dinner_event_id = event.id if event else None


def _closed_sales(event):
    start, end = _day_window_utc(event.event_date)
    return PosSale.query.filter(PosSale.opened_at >= start, PosSale.opened_at < end, PosSale.status == 'closed',
                                PosSale.is_practice.is_(False)).order_by(PosSale.id).all()


def event_sales(event):
    applied = _applied_payment_ids(event)
    return [sale for sale in _closed_sales(event) if belongs(sale, event, applied)]


def retag(event):
    """Vuelve a marcar las ventas cerradas del día de la cena (al cambiar su producto). No hace commit."""
    applied = _applied_payment_ids(event)
    changed = 0
    for sale in _closed_sales(event):
        row = db.session.get(Sale, sale.sale_id) if sale.sale_id else None
        if row is None:
            continue
        wanted = event.id if belongs(sale, event, applied) else None
        if wanted is None and row.dinner_event_id != event.id:
            continue  # es de otra cena del mismo día o del café: no es nuestra
        if row.dinner_event_id != wanted:
            row.dinner_event_id = wanted
            changed += 1
    return changed


def _deposits(event):
    paid = DinnerReservation.query.filter(DinnerReservation.event_id == event.id,
                                          DinnerReservation.paid_amount.isnot(None)).all()
    confirmed = [r for r in paid if r.status == 'confirmada']
    applied = [r for r in confirmed if r.applied_payment_id is not None]
    pending = [r for r in confirmed if r.applied_payment_id is None]
    cancelled = [r for r in paid if r.status != 'confirmada']
    refunded = [r for r in cancelled if r.deposit_refunded is True]
    kept = [r for r in cancelled if r.deposit_refunded is not True]

    def block(rows):
        return {'count': len(rows), 'amount': _money(sum((r.paid_amount for r in rows), ZERO))}

    return {'paid': block(paid), 'applied': block(applied), 'not_applied': block(pending),
            'refunded': block(refunded), 'kept': block(kept)}


def summary(event):
    sales = event_sales(event)
    deposit_method = event.deposit_payment_method_id
    by_method = {}
    deposits_in_sales = ZERO
    for sale in sales:
        for payment in active_payments(sale):
            if payment.payment_method_id == deposit_method:
                deposits_in_sales += payment.amount
                continue
            by_method[payment.method_name] = by_method.get(payment.method_name, ZERO) + payment.amount
    sales_total = sum((s.total for s in sales), ZERO)
    deposits = _deposits(event)
    # Señas que no pasaron por una venta del POS: sin aplicar (todavía o no vino) y de canceladas sin devolver.
    outside = Decimal(str(deposits['not_applied']['amount'])) + Decimal(str(deposits['kept']['amount']))
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    return {
        'product_id': event.product_id,
        'products': [{'id': p.id, 'name': p.name} for p in products],
        'sales': {'count': len(sales), 'people': sum(s.people or 0 for s in sales), 'total': _money(sales_total)},
        'collected': [{'method': name, 'amount': _money(amount)} for name, amount in sorted(by_method.items())],
        'collected_total': _money(sum(by_method.values(), ZERO)),
        'deposits_in_sales': _money(deposits_in_sales),
        'deposits': deposits,
        'total': _money(sales_total + outside),
    }


def set_product(event, product_id):
    """Cambia el producto de la cena y vuelve a marcar sus ventas. Devuelve si cambió. No hace commit."""
    from app.services.dinner.errors import DinnerError

    if product_id in (None, ''):
        value = None
    else:
        try:
            value = int(product_id)
        except (TypeError, ValueError):
            raise DinnerError('El producto es inválido')
        if db.session.get(Product, value) is None:
            raise DinnerError('El producto no existe')
    if value == event.product_id:
        return False
    event.product_id = value
    db.session.flush()
    retag(event)
    return True
