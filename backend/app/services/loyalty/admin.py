"""Administración de fidelización. Cada cambio queda en loyalty_change_log y hace commit."""
from datetime import datetime

from app.extensions import db
from app.models import ProductCategory, ProductVariant
from app.models.loyalty import Customer, LoyaltyChangeLog, LoyaltySettings, Reward, new_qr_token
from app.services.loyalty import schedule
from app.services.loyalty.errors import LoyaltyError


def _log(user, entity, entity_id, field, old, new, reason=None):
    db.session.add(LoyaltyChangeLog(entity=entity, entity_id=entity_id, field=field,
                                    old_value=None if old is None else str(old),
                                    new_value=None if new is None else str(new), reason=reason, user_id=user.id))


def _int(value, label, minimum, maximum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise LoyaltyError(f'{label} tiene que ser un número entero')
    if isinstance(value, bool) or number < minimum or (maximum is not None and number > maximum):
        rango = f'entre {minimum} y {maximum}' if maximum is not None else f'mayor o igual a {minimum}'
        raise LoyaltyError(f'{label} tiene que ser {rango}')
    return number


def set_variant_cafecitos(user, variant_ids, cafecitos):
    cafecitos = _int(cafecitos, 'Los cafecitos', 0, 1000)
    if not isinstance(variant_ids, list) or not variant_ids:
        raise LoyaltyError('Elegí al menos una variante')
    variants = ProductVariant.query.filter(ProductVariant.id.in_([int(v) for v in variant_ids])).all()
    if len(variants) != len(set(variant_ids)):
        raise LoyaltyError('Alguna variante no existe', 404)
    for variant in variants:
        if variant.cafecitos != cafecitos:
            _log(user, 'variant', variant.id, 'cafecitos', variant.cafecitos, cafecitos)
            variant.cafecitos = cafecitos
    db.session.commit()
    return variants


def _reward_fields(data, partial):
    fields = {}
    if 'name' in data or not partial:
        name = (data.get('name') or '').strip()
        if not name:
            raise LoyaltyError('El premio necesita un nombre')
        fields['name'] = name[:100]
    if 'cost' in data or not partial:
        fields['cost'] = _int(data.get('cost'), 'El costo', 1, 100000)
    if 'is_active' in data:
        fields['is_active'] = bool(data.get('is_active'))
    if 'position' in data:
        fields['position'] = _int(data.get('position'), 'La posición', 0)
    return fields


def _ids(value, label):
    if value is None:
        return []
    if not isinstance(value, list):
        raise LoyaltyError(f'{label} tiene que ser una lista')
    try:
        return sorted({int(v) for v in value if not isinstance(v, bool)})
    except (TypeError, ValueError):
        raise LoyaltyError(f'{label} tiene que ser una lista de números')


def _reward_items(data, partial, reward=None):
    """Variantes y categorías que entrega el premio. Devuelve solo las listas que vienen en `data`."""
    items = {}
    if 'variant_ids' in data or not partial:
        ids = _ids(data.get('variant_ids'), 'Los productos')
        variants = ProductVariant.query.filter(ProductVariant.id.in_(ids)).all() if ids else []
        if len(variants) != len(ids):
            raise LoyaltyError('Algún producto no existe', 404)
        items['variants'] = variants
    if 'category_ids' in data or not partial:
        ids = _ids(data.get('category_ids'), 'Las categorías')
        categories = ProductCategory.query.filter(ProductCategory.id.in_(ids)).all() if ids else []
        if len(categories) != len(ids):
            raise LoyaltyError('Alguna categoría no existe', 404)
        items['categories'] = categories
    variants = items.get('variants', reward.variants if reward else [])
    categories = items.get('categories', reward.categories if reward else [])
    if not variants and not categories:
        raise LoyaltyError('Elegí al menos un producto o una categoría que entregue el premio')
    return items


def _variant_label(v):
    return f'{v.product.name} · {v.name}'


def _items_label(field, rows):
    names = sorted(_variant_label(r) if field == 'variants' else r.name for r in rows)
    return ', '.join(names) or None


def _log_value(value):
    return value.isoformat() if hasattr(value, 'isoformat') else value


def create_reward(user, data):
    data = data or {}
    fields = _reward_fields(data, partial=False)
    fields.update(schedule.parse_fields(data))
    items = _reward_items(data, partial=False)
    reward = Reward(**fields, **items)
    db.session.add(reward)
    db.session.flush()
    _log(user, 'reward', reward.id, 'created', None, reward.name)
    db.session.commit()
    return reward


def update_reward(user, reward_id, data):
    data = data or {}
    reward = db.session.get(Reward, reward_id)
    if reward is None:
        raise LoyaltyError('El premio no existe', 404)
    fields = _reward_fields(data, partial=True)
    fields.update(schedule.parse_fields(data, reward))
    for field, value in fields.items():
        if getattr(reward, field) != value:
            _log(user, 'reward', reward.id, field, _log_value(getattr(reward, field)), _log_value(value))
            setattr(reward, field, value)
    for field, rows in _reward_items(data, partial=True, reward=reward).items():
        current = getattr(reward, field)
        if {r.id for r in current} != {r.id for r in rows}:
            _log(user, 'reward', reward.id, field, _items_label(field, current), _items_label(field, rows))
            setattr(reward, field, rows)
    db.session.commit()
    return reward


def update_settings(user, active_days=None, show_qr=None, welcome_cafecitos=None):
    """Actualiza sólo los campos que vienen (None = no tocar)."""
    settings = LoyaltySettings.get()
    changes = {}
    if active_days is not None:
        changes['active_days'] = _int(active_days, 'El período de activos', 1, 365)
    if show_qr is not None:
        if not isinstance(show_qr, bool):
            raise LoyaltyError('Mostrar QR tiene que ser sí o no')
        changes['show_qr'] = show_qr
    if welcome_cafecitos is not None:
        changes['welcome_cafecitos'] = _int(welcome_cafecitos, 'Los cafecitos de bienvenida', 0, 100)
    for field, value in changes.items():
        if getattr(settings, field) != value:
            _log(user, 'settings', settings.id, field, getattr(settings, field), value)
            setattr(settings, field, value)
            settings.updated_at = datetime.utcnow()
            settings.updated_by = user.id
    db.session.commit()
    return settings


def regenerate_qr(user, customer_id):
    customer = db.session.get(Customer, customer_id)
    if customer is None:
        raise LoyaltyError('El cliente no existe', 404)
    customer.qr_token = new_qr_token()
    _log(user, 'customer', customer.id, 'qr_token', 'anterior', 'nuevo')
    db.session.commit()
    return customer
