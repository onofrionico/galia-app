"""Pedidos de PedidosYa → ventas del POS.

Flujo indirecto: el local acepta el pedido en la tablet de PedidosYa y el middleware nos manda solo los aceptados.
Cada pedido crea una venta de delivery ya confirmada (va a cocina y descuenta stock), con el cobro de PedidosYa
(online o efectivo) y cerrada. Una cancelación posterior anula los pagos y la venta.
"""
from decimal import Decimal

from app.extensions import db
from app.models import PaymentMethod, Product, ProductCategory, ProductVariant, User
from app.models.pedidosya import PedidosYaEvent, PedidosYaProductMap
from app.models.pos import PosDiscount, PosSale, PosSaleItem
from app.services.fiscal import guard
from app.services.pedidosya import parsing
from app.services.pedidosya import settings as py_settings
from app.services.pos import audit, pricing, projection, stock_hooks
from app.services.pos.cash_service import current_session_id
from app.services.pos.closing import close_sale_rows
from app.services.pos.common import active_payments, now, recalc
from app.services.pos.payment_service import append_payment
from app.services.pos.sale_service import assign_number, cancel_sale_rows, confirm_pending
from app.utils.timezone_utils import get_current_date_argentina

CHANNEL = 'pedidosya'
UNMAPPED_CATEGORY = 'PedidosYa'
UNMAPPED_PRODUCT = 'Producto de PedidosYa sin mapear'
CANCEL_REASON = 'Cancelado por PedidosYa'


class NotConfigured(Exception):
    pass


def _operator(settings):
    missing = py_settings.missing(settings)
    if missing:
        raise NotConfigured('Falta configurar PedidosYa: ' + ', '.join(missing))
    return db.session.get(User, settings.operator_user_id)


def find_sale(token):
    return PosSale.query.filter_by(channel=CHANNEL, external_id=token).first()


def _unmapped_variant():
    """Variante comodín (producto inactivo, fuera de la carta) para lo que todavía no está mapeado."""
    product = Product.query.filter_by(name=UNMAPPED_PRODUCT).first()
    if product is None:
        category = ProductCategory.query.filter_by(name=UNMAPPED_CATEGORY).first()
        if category is None:
            category = ProductCategory(name=UNMAPPED_CATEGORY)
            db.session.add(category)
            db.session.flush()
        product = Product(name=UNMAPPED_PRODUCT, category_id=category.id, is_active=False)
        db.session.add(product)
        db.session.flush()
    variant = ProductVariant.query.filter_by(product_id=product.id).first()
    if variant is None:
        variant = ProductVariant(product_id=product.id, name='Unidad', price=Decimal('0'), stock_quantity=0,
                                 min_stock=0, is_active=False)
        db.session.add(variant)
        db.session.flush()
    return variant


def resolve_variant(line):
    """Mapeo explícito por código (o por nombre, si PedidosYa no manda código). None: sin mapear."""
    key = line.code or line.name
    mapping = PedidosYaProductMap.query.filter_by(pedidosya_code=key[:120]).first()
    return db.session.get(ProductVariant, mapping.product_variant_id) if mapping else None


def _note(line, mapped):
    parts = []
    if not mapped:
        parts.append(f'Sin mapear: {line.name}')
    if line.toppings:
        parts.append('Con: ' + ', '.join(
            t.name if t.quantity == 1 else f'{t.name} x{t.quantity.normalize()}' for t in line.toppings))
    if line.comment:
        parts.append(line.comment)
    return ' · '.join(parts)[:255] or None


def _build_item(user, line):
    variant = resolve_variant(line)
    mapped = variant is not None
    if not mapped:
        variant = _unmapped_variant()
    modifiers_total = pricing.money(sum((t.price * t.quantity for t in line.toppings), Decimal('0')))
    quantity = line.quantity.quantize(Decimal('0.001'))
    return PosSaleItem(
        product_variant_id=variant.id,
        product_name=(variant.product.name if mapped else line.name)[:200],
        variant_name=variant.name[:100],
        unit_price=line.unit_price, quantity=quantity, modifiers_total=modifiers_total,
        note=_note(line, mapped),
        line_total=pricing.line_total(quantity, line.unit_price, modifiers_total),
        status='pending', created_by=user.id, created_at=now()), mapped


def _comment(order):
    head = f'PedidosYa #{order.code}' if order.code else 'PedidosYa'
    if order.expedition_type and order.expedition_type.lower() == 'pickup':
        head += ' (retira)'
    return f'{head} · {order.comment}'[:500] if order.comment else head


def create_sale(settings, order):
    """Crea la venta del pedido (si no existe). Devuelve (venta, creada). No hace commit."""
    existing = find_sale(order.token)
    if existing is not None:
        return existing, False
    user = _operator(settings)
    sale = PosSale(business_date=get_current_date_argentina(), sale_type='delivery', channel=CHANNEL,
                   external_id=order.token, customer_name=(order.customer_name or '')[:100] or None,
                   comment=_comment(order), waiter_id=user.id, status='open', opened_at=now(), opened_by=user.id,
                   is_practice=False)
    assign_number(sale)
    audit.record(sale, user, 'opened', sale_type='delivery', channel=CHANNEL, order_token=order.token,
                 order_code=order.code)
    unmapped = []
    for line in order.lines:
        item, mapped = _build_item(user, line)
        sale.items.append(item)
        if not mapped:
            unmapped.append(line.name)
    confirm_pending(sale, user)
    if order.discount_total > 0:
        sale.discounts.append(PosDiscount(kind='amount', value=order.discount_total, reason='Descuento de PedidosYa',
                                          created_by=user.id, created_at=now()))
    recalc(sale)
    sale.status = 'billing'
    sale.billing_at = now()
    audit.record(sale, user, 'bill_requested', total=sale.total)
    method_id = settings.online_payment_method_id if order.paid_online else settings.cash_payment_method_id
    method = db.session.get(PaymentMethod, method_id)
    if sale.total > 0:
        append_payment(user, sale, method, sale.total, cash_session_id=current_session_id(False))
    else:
        close_sale_rows(sale, user)
    if unmapped:
        audit.record(sale, user, 'pedidosya_unmapped', products=unmapped)
    return sale, True


def cancel_sale(settings, sale, message=None):
    """Anula los pagos y la venta de un pedido que PedidosYa canceló. No hace commit."""
    if sale.status == 'cancelled':
        return False
    user = _operator(settings)
    guard.ensure_sale_can_be_cancelled(sale)
    reason = f'{CANCEL_REASON}: {message}'[:255] if message else CANCEL_REASON
    if sale.status == 'closed':
        projection.unproject(sale)
        sale.closed_at = None
        sale.closed_by = None
    session_id = current_session_id(False)
    for payment in active_payments(sale):
        payment.cancelled_at = now()
        payment.cancelled_by = user.id
        payment.cancel_reason = reason
        payment.cancel_cash_session_id = session_id
        audit.record(sale, user, 'payment_cancelled', payment_id=payment.id, amount=payment.amount, reason=reason)
    cancel_sale_rows(sale, user, reason)
    audit.record(sale, user, 'cancelled', reason=reason, channel=CHANNEL)
    return True


def _pending_cancellation(token):
    return (PedidosYaEvent.query.filter_by(kind='status', order_token=token, sale_id=None)
            .filter(PedidosYaEvent.status.in_(parsing.CANCELLED_STATUSES)).order_by(PedidosYaEvent.id).first())


def handle_order(event):
    """Procesa un aviso de pedido nuevo ya guardado. Devuelve la venta. No hace commit."""
    settings = py_settings.get_settings()
    order = parsing.parse_order(event.payload)
    event.order_token = order.token
    if order.test:
        event.processed_at = now()
        event.error = 'Pedido de prueba: no se carga en el POS'
        return None
    sale, _created = create_sale(settings, order)
    event.sale_id = sale.id
    event.processed_at = now()
    # La cancelación pudo llegar antes que el pedido: se aplica ahora.
    pending = _pending_cancellation(order.token)
    if pending is not None:
        _status, message = parsing.parse_status(pending.payload)
        cancel_sale(settings, sale, message)
        pending.sale_id = sale.id
        pending.processed_at = now()
    return sale


def handle_status(event, token):
    """Procesa un cambio de estado de un pedido. Devuelve la venta, si ya existe. No hace commit."""
    settings = py_settings.get_settings()
    status, message = parsing.parse_status(event.payload)
    event.order_token = token[:80]
    event.status = status[:40]
    sale = find_sale(token)
    if sale is None:
        # Todavía no llegó el pedido: queda guardado y se aplica cuando llegue.
        return None
    event.sale_id = sale.id
    if status in parsing.CANCELLED_STATUSES:
        cancel_sale(settings, sale, message)
    event.processed_at = now()
    return sale
