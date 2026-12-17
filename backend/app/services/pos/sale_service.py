"""Operaciones sobre ventas del POS.

Cada función pública es una transacción completa: valida, aplica, audita y hace commit. Si
algo falla levanta PosError (o ValueError por datos inválidos) antes del commit; la ruta
hace rollback.
"""
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func

from app.extensions import db
from app.models import ProductVariant
from app.models.pos import (ACTIVE_SALE_STATUSES, ModifierGroup, ModifierOption, PosDiscount, PosSale,
                            PosSaleItem, PosSaleItemModifier, PosTable, ProductModifierGroup)
from app.services.pos import audit, pricing, projection, stock_hooks
from app.services.loyalty import wallet
from app.services.pos.cancel_reasons import resolve_reason
from app.services.pos import waiters
from app.services.pos import print_service
from app.services.kitchen import service as kitchen_service
from app.services.fiscal import guard
from app.services import cutover
from app.services.pos.closing import close_if_settled
from app.services.pos.common import (MAX_QUANTITY, active_payments, load_sale, now, parse_id, recalc,
                                     require_module, require_status)
from app.services.pos.errors import PosError, bad_request, not_found
from app.utils.timezone_utils import get_current_date_argentina
from app.utils.validation import clean_str, parse_decimal


def assign_number(sale):
    """Asigna el siguiente número del día. Si otra venta toma el mismo número al mismo tiempo,
    el UNIQUE(business_date, number) hace fallar el commit y la ruta responde 409."""
    last = db.session.query(func.max(PosSale.number)).filter(PosSale.business_date == sale.business_date).scalar()
    sale.number = (last or 0) + 1
    db.session.add(sale)
    db.session.flush()


def open_sale(user, sale_type, table_id=None, people=None, customer_name=None, comment=None, waiter_id=None):
    if sale_type not in ('salon', 'counter'):
        raise bad_request('Tipo de venta inválido')
    customer_name = clean_str(customer_name, 100)
    comment = clean_str(comment, 500)
    table = None
    if sale_type == 'salon':
        table_id = parse_id(table_id, 'La mesa')
        table = PosTable.query.filter_by(id=table_id).with_for_update().first()
        if table is None or not table.is_active:
            raise not_found('La mesa no existe')
        if isinstance(people, bool) or not isinstance(people, int) or not 1 <= people <= 100:
            raise bad_request('Indicá la cantidad de personas')
        existing = PosSale.query.filter(PosSale.table_id == table.id,
                                        PosSale.status.in_(ACTIVE_SALE_STATUSES)).first()
        if existing is not None:
            raise PosError('La mesa ya tiene una venta abierta', 409, sale_id=existing.id)
    else:
        require_module(user, 'POS', 'Solo la caja puede abrir ventas de mostrador')
        people = None
    # El mozo de una venta nueva es siempre quien la abre; para cambiarlo está change_waiter.
    if waiter_id is not None and parse_id(waiter_id, 'El mozo') != user.id:
        raise bad_request('La venta se abre a nombre de quien la abre')
    waiter = user.id
    sale = PosSale(business_date=get_current_date_argentina(), sale_type=sale_type,
                   table_id=table.id if table else None, people=people, customer_name=customer_name,
                   comment=comment, waiter_id=waiter, status='open', opened_at=now(), opened_by=user.id,
                   is_practice=cutover.practice_mode())
    assign_number(sale)
    audit.record(sale, user, 'opened', sale_type=sale_type, table_id=sale.table_id, people=people)
    db.session.commit()
    return sale


def _validate_modifiers(product_id, option_ids):
    if option_ids is None:
        option_ids = []
    if not isinstance(option_ids, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in option_ids):
        raise bad_request('Modificadores inválidos')
    if len(set(option_ids)) != len(option_ids):
        raise bad_request('Hay modificadores repetidos')
    assigned = [a.group_id for a in ProductModifierGroup.query.filter_by(product_id=product_id).all()]
    groups = (ModifierGroup.query.filter(ModifierGroup.id.in_(assigned), ModifierGroup.is_active.is_(True)).all()
              if assigned else [])
    group_ids = {g.id for g in groups}
    options = ModifierOption.query.filter(ModifierOption.id.in_(option_ids)).all() if option_ids else []
    if len(options) != len(option_ids):
        raise bad_request('Modificador inexistente')
    chosen = defaultdict(int)
    for option in options:
        if not option.is_active or option.group_id not in group_ids:
            raise bad_request(f'El modificador "{option.name}" no corresponde a este producto')
        chosen[option.group_id] += 1
    for group in groups:
        count = chosen.get(group.id, 0)
        if count < group.min_select:
            raise bad_request(f'Elegí al menos {group.min_select} en "{group.name}"')
        if count > group.max_select:
            raise bad_request(f'Podés elegir hasta {group.max_select} en "{group.name}"')
    order = {group_id: index for index, group_id in enumerate(assigned)}
    return sorted(options, key=lambda o: (order.get(o.group_id, 0), o.position, o.id))


def _parse_quantity(value):
    quantity = parse_decimal(value, 'La cantidad', minimum=Decimal('0.001'), maximum=MAX_QUANTITY)
    return quantity.quantize(Decimal('0.001'))


def build_item(user, variant, quantity, options, note=None, free=False, reward_id=None):
    """Arma un ítem pendiente con sus modificadores. `free`: ítem de canje en $0 (recargos incluidos)."""
    modifiers_total = Decimal('0') if free else sum((Decimal(o.price_delta) for o in options), Decimal('0'))
    unit_price = Decimal('0') if free else variant.price
    item = PosSaleItem(product_variant_id=variant.id, product_name=variant.product.name, variant_name=variant.name,
                       unit_price=unit_price, quantity=quantity, modifiers_total=modifiers_total, note=note,
                       line_total=pricing.line_total(quantity, unit_price, modifiers_total), status='pending',
                       created_by=user.id, created_at=now(), reward_id=reward_id)
    for option in options:
        item.modifiers.append(PosSaleItemModifier(
            option_id=option.id, group_name=option.group.name, option_name=option.name,
            price_delta=option.price_delta, supply_id=option.supply_id, supply_quantity=option.supply_quantity))
    return item


def add_item(user, sale_id, product_variant_id, quantity=1, modifier_option_ids=None, note=None):
    sale = load_sale(sale_id)
    require_status(sale, ('open',), 'Solo se agregan ítems a una venta abierta')
    variant_id = parse_id(product_variant_id, 'El producto')
    variant = db.session.get(ProductVariant, variant_id)
    if variant is None or not variant.is_active or not variant.product.is_active:
        raise bad_request('El producto no está disponible')
    quantity = _parse_quantity(quantity)
    note = clean_str(note, 255)
    options = _validate_modifiers(variant.product_id, modifier_option_ids)
    # Sin nota, el mismo producto (variante y modificadores) se suma al renglón pendiente que ya está.
    twin = None if note else _pending_twin(sale, variant.id, [o.id for o in options], variant.price)
    if twin is not None:
        _set_quantity(twin, twin.quantity + quantity)
        item = twin
    else:
        item = build_item(user, variant, quantity, options, note)
        sale.items.append(item)
    recalc(sale)
    audit.record(sale, user, 'item_added', item=item, product=item.product_name, variant=item.variant_name,
                 quantity=quantity, modifiers=[o.name for o in options], note=note)
    db.session.commit()
    return sale


def _groupable(item):
    """Renglón pendiente que puede sumar unidades iguales: sin nota y que no sea un canje."""
    return item.status == 'pending' and not item.note and item.reward_id is None


def _pending_twin(sale, variant_id, option_ids, unit_price, exclude=None):
    """Renglón pendiente sin nota con la misma variante, modificadores y precio, o None."""
    wanted = sorted(option_ids)
    for item in sale.items:
        if (item is not exclude and _groupable(item) and item.product_variant_id == variant_id
                and item.unit_price == unit_price and sorted(m.option_id for m in item.modifiers) == wanted):
            return item
    return None


def _set_quantity(item, quantity):
    if quantity > MAX_QUANTITY:
        raise bad_request('La cantidad es demasiado grande')
    item.quantity = quantity
    item.line_total = pricing.line_total(quantity, item.unit_price, item.modifiers_total)


def set_item_quantity(user, sale_id, item_id, quantity):
    """Cambia la cantidad de un renglón pendiente (los +/− de la tanda antes de confirmarla)."""
    sale = load_sale(sale_id)
    require_status(sale, ('open',), 'Solo se cambian cantidades de una venta abierta')
    item = _find_item(sale, item_id)
    if item.status != 'pending':
        raise PosError('El ítem ya fue confirmado; la cantidad no se puede cambiar')
    if item.reward_id is not None:
        raise PosError('La cantidad de un canje no se puede cambiar')
    quantity = _parse_quantity(quantity)
    if quantity == item.quantity:
        return sale
    previous = item.quantity
    _set_quantity(item, quantity)
    recalc(sale)
    audit.record(sale, user, 'item_quantity', item=item, product=item.product_name, variant=item.variant_name,
                 previous=previous, quantity=quantity)
    db.session.commit()
    return sale


def _find_item(sale, item_id):
    item_id = parse_id(item_id, 'El ítem')
    item = next((i for i in sale.items if i.id == item_id), None)
    if item is None:
        raise not_found('El ítem no existe en esta venta')
    return item


def delete_item(user, sale_id, item_id):
    sale = load_sale(sale_id)
    require_status(sale, ('open',), 'Solo se borran ítems de una venta abierta')
    item = _find_item(sale, item_id)
    if item.status != 'pending':
        raise PosError('El ítem ya fue confirmado; para quitarlo hay que anularlo')
    if item.is_redemption:
        # El canje no se borra: queda anulado para que sus movimientos de cafecitos conserven el origen.
        wallet.reverse_redemption(item, user)
        item.status = 'cancelled'
        item.cancelled_at = now()
        item.cancelled_by = user.id
        item.cancel_reason = 'Canje quitado antes de confirmar'
        audit.record(sale, user, 'item_deleted', item_id=item.id, product=item.product_name, redemption=True)
        recalc(sale)
        db.session.commit()
        return sale
    audit.record(sale, user, 'item_deleted', item_id=item.id, product=item.product_name, variant=item.variant_name,
                 quantity=item.quantity, modifiers=[m.option_name for m in item.modifiers], note=item.note)
    sale.items.remove(item)
    recalc(sale)
    db.session.commit()
    return sale


def set_item_note(user, sale_id, item_id, note):
    """Pone, cambia o borra la nota de un ítem. Si ya estaba confirmado, avisa a su estación."""
    sale = load_sale(sale_id)
    require_status(sale, ('open', 'billing'), 'Solo se cambian notas de una venta activa')
    item = _find_item(sale, item_id)
    if item.status == 'cancelled':
        raise PosError('El ítem está anulado')
    note = clean_str(note, 255)
    if note == item.note:
        return sale
    item.note = note
    audit.record(sale, user, 'item_note', item=item, product=item.product_name, note=note)
    if item.status == 'confirmed' and note:
        print_service.jobs_for_note(sale, [item], user)
        kitchen_service.on_note(item)
    if _groupable(item):
        # Sin la nota vuelve a ser igual a otro renglón pendiente: se juntan en uno.
        twin = _pending_twin(sale, item.product_variant_id, [m.option_id for m in item.modifiers],
                             item.unit_price, exclude=item)
        if twin is not None:
            _set_quantity(twin, twin.quantity + item.quantity)
            audit.record(sale, user, 'item_merged', item=twin, merged_item_id=item.id, product=twin.product_name,
                         quantity=item.quantity)
            sale.items.remove(item)
            recalc(sale)
    db.session.commit()
    return sale


def confirm_pending(sale, user):
    """Confirma los ítems pendientes como una tanda nueva y descuenta su stock. No hace commit."""
    pending = [i for i in sale.items if i.status == 'pending']
    if not pending:
        return []
    batch = max((i.batch or 0) for i in sale.items) + 1
    timestamp = now()
    for item in pending:
        item.status = 'confirmed'
        item.batch = batch
        item.confirmed_by = user.id
        item.confirmed_at = timestamp
    stock_hooks.consume(pending)
    audit.record(sale, user, 'batch_confirmed', batch=batch, item_ids=[i.id for i in pending])
    print_service.jobs_for_batch(sale, pending, user)
    kitchen_service.tickets_for_batch(sale, pending, print_service.items_by_station)
    return pending


def confirm_batch(user, sale_id):
    sale = load_sale(sale_id)
    require_status(sale, ('open',), 'Solo se confirman pedidos de una venta abierta')
    if not confirm_pending(sale, user):
        raise PosError('No hay ítems nuevos para confirmar')
    db.session.commit()
    return sale


def request_bill(user, sale_id):
    sale = load_sale(sale_id)
    require_status(sale, ('open',), 'La venta no está abierta')
    if any(i.status == 'pending' for i in sale.items):
        raise PosError('Confirmá o borrá los ítems pendientes antes de pedir la cuenta')
    if not any(i.status == 'confirmed' for i in sale.items):
        raise PosError('La venta no tiene ítems confirmados')
    sale.status = 'billing'
    sale.billing_at = now()
    audit.record(sale, user, 'bill_requested', total=sale.total)
    db.session.commit()
    return sale


def reopen(user, sale_id):
    sale = load_sale(sale_id)
    require_status(sale, ('billing',), 'Solo se reabre una venta en cobro')
    sale.status = 'open'
    sale.billing_at = None
    audit.record(sale, user, 'reopened')
    db.session.commit()
    return sale


def _cancel_item_row(item, user, reason, reason_id=None):
    item.status = 'cancelled'
    item.cancelled_at = now()
    item.cancelled_by = user.id
    item.cancel_reason = reason
    item.cancel_reason_id = reason_id
    for discount in item.discounts:
        if discount.cancelled_at is None:
            discount.cancelled_at = now()
            discount.cancelled_by = user.id


def cancel_item(user, sale_id, item_id, reason, reason_id=None):
    reason, reason_id = resolve_reason(reason_id, reason)
    sale = load_sale(sale_id)
    require_status(sale, ACTIVE_SALE_STATUSES, 'Solo se anulan ítems de una venta abierta o en cobro')
    item = _find_item(sale, item_id)
    if item.status == 'pending':
        raise PosError('El ítem está pendiente: borralo en lugar de anularlo')
    if item.status == 'cancelled':
        raise PosError('El ítem ya está anulado')
    _cancel_item_row(item, user, reason, reason_id)
    if item.is_redemption:
        wallet.reverse_redemption(item, user)
    print_service.jobs_for_void(sale, [item], user, reason)
    kitchen_service.on_void([item])
    stock_hooks.restore([item])
    recalc(sale)
    if sale.total < sale.paid_total:
        raise PosError('El total quedaría por debajo de lo ya pagado; anulá un pago primero')
    audit.record(sale, user, 'item_cancelled', item=item, product=item.product_name, quantity=item.quantity,
                 reason=reason, reason_id=reason_id)
    close_if_settled(sale, user)
    db.session.commit()
    return sale


def cancel_sale_rows(sale, user, reason, reason_id=None):
    """Anula una venta sin pagos activos: ítems, descuentos y stock. No hace commit."""
    confirmed = [i for i in sale.items if i.status == 'confirmed']
    for item in sale.items:
        if item.is_redemption:
            wallet.reverse_redemption(item, user)
    wallet.reverse_sale_credits(sale, user)
    for item in sale.items:
        if item.status != 'cancelled':
            _cancel_item_row(item, user, reason, reason_id)
    for discount in sale.discounts:
        if discount.cancelled_at is None:
            discount.cancelled_at = now()
            discount.cancelled_by = user.id
    stock_hooks.restore(confirmed)
    print_service.jobs_for_void(sale, confirmed, user, reason)
    kitchen_service.on_void(confirmed)
    sale.status = 'cancelled'
    sale.cancelled_at = now()
    sale.cancelled_by = user.id
    sale.cancel_reason = reason
    sale.cancel_reason_id = reason_id
    recalc(sale)


def cancel_sale(user, sale_id, reason, reason_id=None):
    reason, reason_id = resolve_reason(reason_id, reason)
    sale = load_sale(sale_id)
    guard.ensure_sale_can_be_cancelled(sale)
    require_status(sale, tuple(ACTIVE_SALE_STATUSES) + ('closed',),
                   'Solo se anula una venta abierta, en cobro o cerrada sin pagos')
    if active_payments(sale):
        raise PosError('La venta tiene pagos; anulalos antes de anular la venta')
    if sale.status == 'closed':
        projection.unproject(sale)
        sale.closed_at = None
        sale.closed_by = None
    cancel_sale_rows(sale, user, reason, reason_id)
    audit.record(sale, user, 'cancelled', reason=reason, reason_id=reason_id)
    db.session.commit()
    return sale


def move_sale(user, sale_id, table_id):
    sale = load_sale(sale_id)
    require_status(sale, ACTIVE_SALE_STATUSES, 'Solo se mueve una venta abierta o en cobro')
    if sale.sale_type != 'salon':
        raise PosError('Las ventas de mostrador no tienen mesa')
    table_id = parse_id(table_id, 'La mesa')
    if table_id == sale.table_id:
        raise bad_request('La venta ya está en esa mesa')
    target = PosTable.query.filter_by(id=table_id).with_for_update().first()
    if target is None or not target.is_active:
        raise not_found('La mesa no existe')
    busy = PosSale.query.filter(PosSale.table_id == target.id, PosSale.status.in_(ACTIVE_SALE_STATUSES)).first()
    if busy is not None:
        raise PosError('La mesa de destino está ocupada', 409, sale_id=busy.id)
    previous = sale.table_id
    sale.table_id = target.id
    audit.record(sale, user, 'moved', from_table_id=previous, to_table_id=target.id)
    db.session.commit()
    return sale


def _split_line(item, quantity, target):
    """Pasa `quantity` unidades de `item` a un renglón nuevo en `target`, repartiendo descuentos."""
    original = Decimal(item.quantity)
    clone = PosSaleItem(product_variant_id=item.product_variant_id, product_name=item.product_name,
                        variant_name=item.variant_name, unit_price=item.unit_price, quantity=quantity,
                        modifiers_total=item.modifiers_total, note=item.note,
                        line_total=pricing.line_total(quantity, item.unit_price, item.modifiers_total),
                        status='confirmed', batch=item.batch, created_by=item.created_by,
                        created_at=item.created_at, confirmed_by=item.confirmed_by, confirmed_at=item.confirmed_at,
                        # La parte separada sigue en la misma comanda de cocina y con el mismo estado.
                        kitchen_ticket_id=item.kitchen_ticket_id, prep_started_at=item.prep_started_at,
                        prep_started_by=item.prep_started_by, prep_ready_at=item.prep_ready_at,
                        prep_ready_by=item.prep_ready_by, delivered_at=item.delivered_at,
                        delivered_by=item.delivered_by)
    for modifier in item.modifiers:
        clone.modifiers.append(PosSaleItemModifier(
            option_id=modifier.option_id, group_name=modifier.group_name, option_name=modifier.option_name,
            price_delta=modifier.price_delta, supply_id=modifier.supply_id,
            supply_quantity=modifier.supply_quantity))
    target.items.append(clone)
    item.quantity = original - quantity
    item.line_total = pricing.line_total(item.quantity, item.unit_price, item.modifiers_total)
    db.session.flush()
    for discount in list(item.discounts):
        if discount.cancelled_at is not None:
            continue
        if discount.kind == 'percent':
            part = Decimal(discount.value)
        else:
            part = pricing.split_value(discount.value, quantity, original)
            discount.value = Decimal(discount.value) - part
        if part > 0:
            # SQLAlchemy 2.0: asignar la relación no agrega el objeto a la sesión; hay que agregarlo.
            db.session.add(PosDiscount(sale=target, item=clone, template_id=discount.template_id,
                                       kind=discount.kind, value=part, amount=Decimal('0'), reason=discount.reason,
                                       created_by=discount.created_by, created_at=discount.created_at))
    return clone


def split_sale(user, sale_id, lines):
    sale = load_sale(sale_id)
    require_status(sale, ACTIVE_SALE_STATUSES, 'Solo se divide una venta abierta o en cobro')
    if active_payments(sale):
        raise PosError('La venta tiene pagos; anulalos antes de dividir')
    if not isinstance(lines, list) or not lines:
        raise bad_request('Elegí los ítems a separar')
    requested = defaultdict(Decimal)
    for line in lines:
        if not isinstance(line, dict):
            raise bad_request('Ítem inválido')
        requested[parse_id(line.get('item_id'), 'El ítem')] += _parse_quantity(line.get('quantity'))
    items = {i.id: i for i in sale.items}
    for item_id, quantity in requested.items():
        item = items.get(item_id)
        if item is None or item.status != 'confirmed':
            raise bad_request('Solo se separan ítems confirmados de esta venta')
        if quantity > Decimal(item.quantity):
            raise bad_request(f'No hay tantas unidades de {item.product_name}')
        if item.is_redemption and quantity != Decimal(item.quantity):
            raise bad_request('Un canje se separa entero')
    new = PosSale(business_date=get_current_date_argentina(), sale_type=sale.sale_type, table_id=sale.table_id,
                  people=1 if sale.sale_type == 'salon' else None, customer_name=sale.customer_name,
                  waiter_id=sale.waiter_id, status='billing', opened_at=now(), opened_by=user.id,
                  billing_at=now(), split_from_id=sale.id, is_practice=sale.is_practice,
                  customer_id=sale.customer_id)
    assign_number(new)
    moved = []
    for item_id, quantity in requested.items():
        item = items[item_id]
        if quantity == Decimal(item.quantity):
            item.sale = new
            for discount in list(item.discounts):
                discount.sale = new
            moved.append({'item_id': item.id, 'quantity': quantity})
        else:
            clone = _split_line(item, quantity, new)
            moved.append({'item_id': item.id, 'new_item_id': clone.id, 'quantity': quantity})
    recalc(sale)
    recalc(new)
    audit.record(sale, user, 'split_out', to_sale_id=new.id, items=moved)
    audit.record(new, user, 'split_in', from_sale_id=sale.id, items=moved)
    if not any(i.status != 'cancelled' for i in sale.items):
        cancel_sale_rows(sale, user, 'Dividida')
        audit.record(sale, user, 'cancelled', reason='Dividida')
    db.session.commit()
    return new


def change_waiter(user, sale_id, waiter_id):
    require_module(user, 'POS', 'Solo la caja puede cambiar el mozo')
    sale = load_sale(sale_id)
    require_status(sale, ACTIVE_SALE_STATUSES, 'Solo se cambia el mozo de una venta abierta o en cobro')
    waiter = waiters.get_waiter(waiter_id)
    if waiter.id == sale.waiter_id:
        raise bad_request('La venta ya tiene ese mozo')
    previous = sale.waiter_id
    sale.waiter_id = waiter.id
    audit.record(sale, user, 'waiter_changed', from_waiter_id=previous, to_waiter_id=waiter.id)
    db.session.commit()
    return sale
