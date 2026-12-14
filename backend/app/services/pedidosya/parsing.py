"""Lee los avisos de PedidosYa (POS Plugin API de Delivery Hero) a una forma propia.

⚠️ Los nombres de los campos salen de la documentación pública de la Integration Middleware y de integraciones
abiertas. Hay que confirmarlos contra el esquema oficial (pos-plugin-api, "Dispatch Order") cuando PedidosYa
nos dé acceso a staging. Todo lo que depende del formato está en este archivo.
"""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

CANCELLED_STATUSES = ('ORDER_CANCELLED',)


class InvalidPayload(ValueError):
    pass


@dataclass
class Topping:
    name: str
    price: Decimal
    quantity: Decimal


@dataclass
class Line:
    code: str | None
    name: str
    quantity: Decimal
    unit_price: Decimal
    comment: str | None = None
    toppings: list = field(default_factory=list)


@dataclass
class Order:
    token: str
    code: str | None
    customer_name: str | None
    comment: str | None
    lines: list
    discount_total: Decimal
    paid_online: bool
    expedition_type: str | None
    test: bool


def _money(value, label):
    if value is None or value == '':
        return Decimal('0')
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise InvalidPayload(f'{label} inválido: {value!r}')
    if amount < 0 or not amount.is_finite():
        raise InvalidPayload(f'{label} inválido: {value!r}')
    return amount.quantize(Decimal('0.01'))


def _quantity(value):
    try:
        quantity = Decimal(str(value if value not in (None, '') else 1))
    except (InvalidOperation, ValueError):
        raise InvalidPayload(f'Cantidad inválida: {value!r}')
    if quantity <= 0 or quantity > 1000:
        raise InvalidPayload(f'Cantidad inválida: {value!r}')
    return quantity


def _text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _customer_name(customer):
    if not isinstance(customer, dict):
        return None
    parts = [_text(customer.get('firstName')), _text(customer.get('lastName'))]
    return ' '.join(p for p in parts if p) or _text(customer.get('name'))


def _toppings(raw):
    toppings = []
    for t in raw or []:
        if not isinstance(t, dict):
            continue
        toppings.append(Topping(name=_text(t.get('name')) or 'Agregado', price=_money(t.get('price'), 'Precio'),
                                quantity=_quantity(t.get('quantity'))))
        toppings.extend(_toppings(t.get('children')))
    return toppings


def _line(raw):
    if not isinstance(raw, dict):
        raise InvalidPayload('Producto inválido')
    name = _text(raw.get('name'))
    if not name:
        raise InvalidPayload('Producto sin nombre')
    quantity = _quantity(raw.get('quantity'))
    # unitPrice es el de una unidad; paidPrice, el del renglón (sin agregados). Sin unitPrice: paidPrice / cantidad.
    if raw.get('unitPrice') not in (None, ''):
        unit = _money(raw.get('unitPrice'), 'Precio')
    else:
        unit = (_money(raw.get('paidPrice'), 'Precio') / quantity).quantize(Decimal('0.01'))
    variation = raw.get('variation')
    if isinstance(variation, dict):
        variation = variation.get('name')
    variation = _text(variation)
    if variation and variation.lower() not in name.lower():
        name = f'{name} ({variation})'
    return Line(code=_text(raw.get('remoteCode')), name=name, quantity=quantity, unit_price=unit,
                comment=_text(raw.get('comment')), toppings=_toppings(raw.get('selectedToppings')))


def _discount_total(order, price):
    discounts = order.get('discounts') or []
    total = sum((_money(d.get('amount'), 'Descuento') for d in discounts if isinstance(d, dict)), Decimal('0'))
    if total == 0:
        total = _money(price.get('discountAmountTotal'), 'Descuento')
    return total


def parse_order(payload):
    if not isinstance(payload, dict):
        raise InvalidPayload('El pedido no es un objeto')
    order = payload.get('order') if isinstance(payload.get('order'), dict) else payload
    token = _text(order.get('token'))
    if not token:
        raise InvalidPayload('El pedido no tiene token')
    products = order.get('products')
    if not isinstance(products, list) or not products:
        raise InvalidPayload('El pedido no tiene productos')
    price = order.get('price') if isinstance(order.get('price'), dict) else {}
    payment = order.get('payment') if isinstance(order.get('payment'), dict) else {}
    comments = order.get('comments') if isinstance(order.get('comments'), dict) else {}
    status = str(payment.get('status') or '').lower()
    return Order(
        token=token[:80],
        code=_text(order.get('code') or order.get('shortCode')),
        customer_name=_customer_name(order.get('customer')),
        comment=_text(comments.get('customerComment')),
        lines=[_line(p) for p in products],
        discount_total=_discount_total(order, price),
        paid_online=status in ('paid', 'prepaid'),
        expedition_type=_text(order.get('expeditionType')),
        test=bool(order.get('test')),
    )


def parse_status(payload):
    """Devuelve (estado, mensaje) de un aviso de cambio de estado."""
    if not isinstance(payload, dict):
        raise InvalidPayload('El aviso no es un objeto')
    status = _text(payload.get('status'))
    if not status:
        raise InvalidPayload('El aviso no tiene estado')
    return status.upper(), _text(payload.get('message'))
