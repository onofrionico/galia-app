"""Resultado económico de las campañas de vouchers.

Por cada canje (voucher con descuento activo en una venta cerrada) se toma el ticket de la venta:
- subtotal: lo que se consumió, a precio de lista;
- pagado: lo que el cliente pagó aparte del voucher (`total` de la venta).

El costo real de una campaña es la mercadería servida menos lo que pagaron:
    costo real = subtotal × % costo de mercadería − pagado
Si da negativo, la campaña dejó plata.

El % de costo de mercadería sale de los gastos directos sobre las ventas cerradas de los últimos
3 meses completos (el mismo cociente que "Gastos directos (% ventas)" de Reportes). No hay costo
por producto cargado, así que es un promedio.

Si una venta tiene varios vouchers, su ticket se reparte entre ellos según lo que descontó cada uno.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func

from app.extensions import db
from app.models.expense import Expense, ExpenseCategory
from app.models.pos import PosDiscount, PosSale
from app.models.sale import Sale
from app.models.vouchers import Voucher, VoucherBatch
from app.utils.timezone_utils import get_current_date_argentina

RATE_MONTHS = 3
ZERO = Decimal('0')


def _money(value):
    return float(Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def _month_start(day, months_back):
    month = day.month - months_back
    year = day.year
    while month < 1:
        month += 12
        year -= 1
    return date(year, month, 1)


def cost_rate(today=None):
    """{'rate': Decimal | None, 'from': date, 'to': date}: gastos directos / ventas de los últimos 3 meses completos."""
    today = today or get_current_date_argentina()
    end = today.replace(day=1) - timedelta(days=1)
    start = _month_start(today, RATE_MONTHS)
    sales = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        Sale.fecha >= start, Sale.fecha <= end, Sale.estado == 'Cerrada').scalar()
    direct = (db.session.query(func.coalesce(func.sum(Expense.importe), 0))
              .join(ExpenseCategory, Expense.category_id == ExpenseCategory.id)
              .filter(Expense.fecha >= start, Expense.fecha <= end, Expense.cancelado.is_(False),
                      ExpenseCategory.expense_type == 'directo').scalar())
    sales, direct = Decimal(sales or 0), Decimal(direct or 0)
    rate = (direct / sales) if sales > 0 else None
    if rate is not None and rate >= 1:
        rate = None  # gastos directos mayores que las ventas: el dato no sirve para estimar
    return {'rate': rate, 'from': start, 'to': end}


def redemptions(batch_ids=None, start=None, end=None):
    """Canjes de ventas cerradas (no de práctica), con el ticket repartido por voucher.

    Devuelve dicts con batch_id, voucher_id, sale_id, discount, subtotal, paid y people (este último
    sin repartir: se cuenta una vez por venta en `summarize`)."""
    query = (db.session.query(PosDiscount, PosSale, Voucher.batch_id)
             .join(PosSale, PosDiscount.sale_id == PosSale.id)
             .join(Voucher, PosDiscount.voucher_id == Voucher.id)
             .filter(PosDiscount.cancelled_at.is_(None), PosDiscount.voucher_id.isnot(None),
                     PosSale.status == 'closed', PosSale.is_practice.is_(False)))
    if batch_ids is not None:
        query = query.filter(Voucher.batch_id.in_(batch_ids))
    if start is not None:
        query = query.filter(PosSale.business_date >= start)
    if end is not None:
        query = query.filter(PosSale.business_date <= end)
    rows = query.all()

    # Lo que descontaron todos los vouchers de cada venta, también los de otras tandas.
    sale_ids = {sale.id for _, sale, _ in rows}
    by_sale = dict(db.session.query(PosDiscount.sale_id, func.sum(PosDiscount.amount))
                   .filter(PosDiscount.sale_id.in_(sale_ids), PosDiscount.cancelled_at.is_(None),
                           PosDiscount.voucher_id.isnot(None))
                   .group_by(PosDiscount.sale_id).all()) if sale_ids else {}
    result = []
    for discount, sale, batch_id in rows:
        amount = Decimal(discount.amount)
        total_discount = Decimal(by_sale.get(sale.id) or 0)
        share = (amount / total_discount) if total_discount > 0 else Decimal('1')
        result.append({'batch_id': batch_id, 'voucher_id': discount.voucher_id, 'sale_id': sale.id,
                       'discount': amount, 'subtotal': Decimal(sale.subtotal) * share,
                       'paid': Decimal(sale.total) * share, 'people': sale.people,
                       'sale_subtotal': Decimal(sale.subtotal), 'sale_paid': Decimal(sale.total)})
    return result


def summarize(rows, rate_info, amount=None):
    """Totales de un grupo de canjes. `amount` (monto de la tanda) habilita el ticket de equilibrio."""
    rate = rate_info['rate']
    subtotal = sum((r['subtotal'] for r in rows), ZERO)
    paid = sum((r['paid'] for r in rows), ZERO)
    discount = sum((r['discount'] for r in rows), ZERO)
    sales = {r['sale_id']: r['people'] for r in rows}
    people_known = [p for p in sales.values() if p]
    merchandise = subtotal * rate if rate is not None else None
    data = {
        'redeemed': len(rows),
        'tickets': len(sales),
        'people': sum(people_known) if people_known else None,
        'discount_total': _money(discount),
        'ticket_subtotal': _money(subtotal),
        'paid_by_customers': _money(paid),
        'average_ticket': _money(subtotal / len(rows)) if rows else None,
        'cost_rate': float((rate * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)) if rate is not None else None,
        'cost_rate_from': rate_info['from'].isoformat(),
        'cost_rate_to': rate_info['to'].isoformat(),
        'merchandise_cost': _money(merchandise) if merchandise is not None else None,
        'real_cost': _money(merchandise - paid) if merchandise is not None else None,
    }
    if amount is not None:
        data['break_even_ticket'] = _money(Decimal(amount) / (1 - rate)) if rate is not None else None
    return data


def batch_economics(batch, rate_info=None, rows=None):
    rate_info = rate_info or cost_rate()
    rows = redemptions(batch_ids=[batch.id]) if rows is None else rows
    return summarize(rows, rate_info, amount=batch.amount)


def report(start, end):
    """Reporte de vouchers canjeados entre `start` y `end` (fecha de negocio de la venta), por tanda."""
    rate_info = cost_rate()
    rows = redemptions(start=start, end=end)
    by_batch = defaultdict(list)
    for row in rows:
        by_batch[row['batch_id']].append(row)
    batches = VoucherBatch.query.filter(VoucherBatch.id.in_(list(by_batch))).all() if by_batch else []
    campaigns = []
    for batch in sorted(batches, key=lambda b: b.id, reverse=True):
        campaigns.append({'id': batch.id, 'name': batch.name, 'amount': float(batch.amount),
                          'issued': len(batch.vouchers),
                          **summarize(by_batch[batch.id], rate_info, amount=batch.amount)})
    return {'period': {'start_date': start.isoformat(), 'end_date': end.isoformat()},
            'campaigns': campaigns, 'totals': summarize(rows, rate_info)}
