from decimal import Decimal
from datetime import datetime

from flask import Blueprint, request, jsonify, current_app
from app.extensions import db
from app.models.product import Product
from app.models.product_variant import ProductVariant
from app.models.product_category import ProductCategory
from app.models.supply import Supply
from app.models.production import ProductComponent
from app.models.menu import FudoProduct
from app.services import cutover, menu_sync_service
from app.utils.fudo_client import FudoClient
from app.utils.jwt_utils import token_required
from app.utils.decorators import module_required, authenticated_only
from app.utils.permissions import check_module_access
from app.utils.validation import clean_str, json_object, parse_decimal
from app.services.menu_image_service import MAX_UPLOAD_BYTES, InvalidImageError, process_image
from app.utils.menu_storage import get_menu_storage, public_url
from app.services.product_fudo_info import (
    FUDO_LOCKED_ERROR, LOCKED_VARIANT_FIELDS, changes_locked, fudo_info, fudo_payload,
    locked_product_fields, product_detail,
)

UPLOAD_OVERHEAD_BYTES = 1024 * 1024  # overhead multipart

# Límites según la capacidad de las columnas Numeric (exclusivos)
MAX_PRICE = Decimal('100000000')      # Numeric(10, 2)
MAX_STOCK = Decimal('10000000')       # Numeric(10, 3)

bp = Blueprint('products', __name__, url_prefix='/api/v1/products')

_BAD_BODY = ({'error': 'El cuerpo de la petición debe ser un objeto JSON'}, 400)


def _bad_body():
    return jsonify(_BAD_BODY[0]), _BAD_BODY[1]


def _fudo_locked():
    return jsonify({'error': FUDO_LOCKED_ERROR}), 409


def _include_cost(user):
    """El costo de la receta sólo se muestra con el módulo RecipeCosts."""
    return check_module_access(user, 'RecipeCosts')


def _valid_id(value):
    return isinstance(value, int) and not isinstance(value, bool)


@bp.route('', methods=['GET'])
@token_required
@authenticated_only
def list_products(current_user):
    category_id = request.args.get('category_id', type=int)
    search = request.args.get('search', '').strip()
    include_inactive = request.args.get('include_inactive', 'false').lower() == 'true'
    page = request.args.get('page', 1, type=int)
    per_page = max(1, min(request.args.get('per_page', 50, type=int), 200))

    fudo_alerts = request.args.get('fudo_alerts', 'false').lower() == 'true'

    query = Product.query
    if fudo_alerts:
        alert_ids = db.session.query(ProductVariant.product_id).filter(
            ProductVariant.fudo_status.in_(['missing', 'inactive']))
        query = query.filter(Product.id.in_(alert_ids))
    elif not include_inactive:
        query = query.filter(Product.is_active == True)
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if search:
        query = query.filter(Product.name.ilike(f'%{search}%'))

    paginated = query.order_by(Product.name).paginate(page=page, per_page=per_page, error_out=False)
    products = [p.to_dict() for p in paginated.items]

    for p in products:
        variants = ProductVariant.query.filter_by(product_id=p['id'], is_active=True).all()
        p['variants'] = [v.to_dict() for v in variants]

    info = fudo_info([p['id'] for p in products])
    for p in products:
        p.update(fudo_payload(info.get(p['id'])))

    return jsonify({
        'products': products,
        'total': paginated.total,
        'page': page,
        'per_page': per_page,
        'pages': paginated.pages
    }), 200


@bp.route('', methods=['POST'])
@token_required
@module_required('Products')
def create_product(current_user):
    data = json_object()
    if data is None:
        return _bad_body()

    try:
        name = clean_str(data.get('name'), 200)
        description = clean_str(data.get('description'))
        image_url = clean_str(data.get('image_url'), 500)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    if not name:
        return jsonify({'error': 'El nombre del producto es requerido'}), 400
    if not data.get('category_id'):
        return jsonify({'error': 'El category_id es requerido'}), 400
    if not _valid_id(data['category_id']):
        return jsonify({'error': 'category_id inválido'}), 400

    if not db.session.get(ProductCategory, data['category_id']):
        return jsonify({'error': 'Categoría no encontrada'}), 404

    product = Product(
        name=name,
        description=description,
        category_id=data['category_id'],
        image_url=image_url,
        track_stock=bool(data.get('track_stock', False)),
    )

    db.session.add(product)
    db.session.commit()
    return jsonify(product.to_dict()), 201


@bp.route('/<int:product_id>', methods=['GET'])
@token_required
@authenticated_only
def get_product(current_user, product_id):
    product = Product.query.get_or_404(product_id)
    return jsonify(product_detail(product, _include_cost(current_user))), 200


@bp.route('/<int:product_id>', methods=['PUT'])
@token_required
@module_required('Products')
def update_product(current_user, product_id):
    product = Product.query.get_or_404(product_id)
    data = json_object()
    if data is None:
        return _bad_body()

    locked = locked_product_fields(fudo_info([product.id]).get(product.id))
    if changes_locked(data, locked, product):
        return _fudo_locked()

    try:
        if 'name' in data:
            name = clean_str(data['name'], 200)
            if not name:
                return jsonify({'error': 'El nombre no puede estar vacío'}), 400
            product.name = name

        if 'category_id' in data:
            if not _valid_id(data['category_id']):
                return jsonify({'error': 'category_id inválido'}), 400
            if not db.session.get(ProductCategory, data['category_id']):
                return jsonify({'error': 'Categoría no encontrada'}), 404
            product.category_id = data['category_id']

        if 'description' in data:
            product.description = clean_str(data['description'])
        if 'image_url' in data:
            product.image_url = clean_str(data['image_url'], 500)
    except ValueError as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 400

    if 'track_stock' in data:
        product.track_stock = bool(data['track_stock'])

    if 'is_active' in data:
        product.is_active = bool(data['is_active'])

    db.session.commit()
    return jsonify(product_detail(product, _include_cost(current_user))), 200


@bp.route('/<int:product_id>', methods=['DELETE'])
@token_required
@module_required('Products')
def delete_product(current_user, product_id):
    product = Product.query.get_or_404(product_id)
    if fudo_info([product.id]):
        return _fudo_locked()
    product.is_active = False
    db.session.commit()
    return jsonify({'message': 'Producto desactivado correctamente'}), 200


@bp.route('/<int:product_id>/variants', methods=['GET'])
@token_required
@authenticated_only
def get_variants(current_user, product_id):
    Product.query.get_or_404(product_id)
    variants = ProductVariant.query.filter_by(product_id=product_id, is_active=True).order_by(ProductVariant.name).all()
    return jsonify({'variants': [v.to_dict() for v in variants], 'total': len(variants)}), 200


@bp.route('/<int:product_id>/variants', methods=['POST'])
@token_required
@module_required('Products')
def create_variant(current_user, product_id):
    Product.query.get_or_404(product_id)
    data = json_object()
    if data is None:
        return _bad_body()

    try:
        name = clean_str(data.get('name'), 100)
        if not name:
            return jsonify({'error': 'El nombre de la variante es requerido'}), 400
        if 'price' not in data:
            return jsonify({'error': 'El precio es requerido'}), 400
        price = parse_decimal(data['price'], 'El precio', maximum=MAX_PRICE)
        stock = parse_decimal(data.get('stock_quantity', 0), 'stock_quantity', maximum=MAX_STOCK)
        min_stock = parse_decimal(data.get('min_stock', 0), 'min_stock', maximum=MAX_STOCK)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    variant = ProductVariant(
        product_id=product_id,
        name=name,
        price=price,
        stock_quantity=stock,
        min_stock=min_stock,
    )

    db.session.add(variant)
    db.session.commit()
    return jsonify(variant.to_dict()), 201


@bp.route('/<int:product_id>/variants/<int:variant_id>', methods=['PUT'])
@token_required
@module_required('Products')
def update_variant(current_user, product_id, variant_id):
    variant = ProductVariant.query.filter_by(id=variant_id, product_id=product_id).first_or_404()
    data = json_object()
    if data is None:
        return _bad_body()
    if variant.fudo_product_id and changes_locked(data, LOCKED_VARIANT_FIELDS, variant):
        return _fudo_locked()

    try:
        updates = {}
        if 'name' in data:
            name = clean_str(data['name'], 100)
            if not name:
                return jsonify({'error': 'El nombre no puede estar vacío'}), 400
            updates['name'] = name
        if 'price' in data:
            updates['price'] = parse_decimal(data['price'], 'El precio', maximum=MAX_PRICE)
        if 'stock_quantity' in data:
            updates['stock_quantity'] = parse_decimal(data['stock_quantity'], 'stock_quantity', maximum=MAX_STOCK)
        if 'min_stock' in data:
            updates['min_stock'] = parse_decimal(data['min_stock'], 'min_stock', maximum=MAX_STOCK)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    for field, value in updates.items():
        setattr(variant, field, value)

    if 'is_active' in data:
        variant.is_active = bool(data['is_active'])

    db.session.commit()
    return jsonify(variant.to_dict()), 200


@bp.route('/<int:product_id>/variants/<int:variant_id>', methods=['DELETE'])
@token_required
@module_required('Products')
def delete_variant(current_user, product_id, variant_id):
    variant = ProductVariant.query.filter_by(id=variant_id, product_id=product_id).first_or_404()
    if variant.fudo_product_id and not cutover.catalog_in_galia():
        if variant.fudo_status != 'missing':
            return _fudo_locked()
        # Ya no existe en Fudo: se desvincula para poder resolver la alerta.
        variant.fudo_product_id = None
        variant.fudo_status = None
    variant.is_active = False
    db.session.commit()
    return jsonify({'message': 'Variante desactivada correctamente'}), 200


@bp.route('/low-stock', methods=['GET'])
@token_required
@authenticated_only
def get_low_stock(current_user):
    low_variants = db.session.query(ProductVariant).filter(
        ProductVariant.stock_quantity <= ProductVariant.min_stock,
        ProductVariant.is_active == True
    ).all()

    low_supplies = db.session.query(Supply).filter(
        Supply.stock_quantity <= Supply.min_stock,
        Supply.is_active == True
    ).all()

    return jsonify({
        'variants': [v.to_dict() for v in low_variants],
        'supplies': [s.to_dict() for s in low_supplies],
        'total_variants': len(low_variants),
        'total_supplies': len(low_supplies),
    }), 200


@bp.route('/<int:product_id>/variants/<int:variant_id>/stock', methods=['PUT'])
@token_required
@module_required('Stock')
def adjust_stock(current_user, product_id, variant_id):
    variant = ProductVariant.query.filter_by(id=variant_id, product_id=product_id).first_or_404()
    data = json_object()
    if data is None:
        return _bad_body()

    if 'stock_quantity' not in data:
        return jsonify({'error': 'stock_quantity es requerido'}), 400

    try:
        variant.stock_quantity = parse_decimal(data['stock_quantity'], 'stock_quantity', maximum=MAX_STOCK)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    db.session.commit()
    return jsonify(variant.to_dict()), 200


@bp.route('/upload-image', methods=['POST'])
@token_required
@module_required('Products')
def upload_image_endpoint(current_user):
    """Sube la imagen de un producto al prefijo público `products/` y devuelve su URL."""
    if request.content_length is not None and request.content_length > MAX_UPLOAD_BYTES + UPLOAD_OVERHEAD_BYTES:
        return jsonify({'error': 'La imagen supera los 10 MB'}), 413
    upload = request.files.get('file')
    if upload is None or upload.filename == '':
        return jsonify({'error': 'No se envió ningún archivo'}), 400
    try:
        body, key = process_image(upload.read(MAX_UPLOAD_BYTES + 1), key_prefix='products/')
    except InvalidImageError as exc:
        return jsonify({'error': str(exc)}), 400
    try:
        get_menu_storage().put(key, body, 'image/webp', 'public, max-age=31536000, immutable')
    except Exception:
        current_app.logger.exception('Error subiendo la imagen del producto')
        return jsonify({'error': 'No se pudo subir la imagen, probá de nuevo'}), 502
    return jsonify({'image_url': public_url(key)}), 200


@bp.route('/sync', methods=['POST'])
@token_required
@module_required('Products')
def sync_fudo(current_user):
    if cutover.catalog_in_galia():
        return jsonify({'error': 'El catálogo ya se maneja en Galia'}), 409
    try:
        stats = menu_sync_service.sync_fudo_products(FudoClient())
    except Exception:
        db.session.rollback()
        current_app.logger.exception('Error sincronizando productos con Fudo')
        return jsonify({'error': 'Error sincronizando con Fudo. Revisá las credenciales o probá más tarde.'}), 502
    return jsonify(stats), 200


@bp.route('/fudo-candidates', methods=['GET'])
@token_required
@authenticated_only
def fudo_candidates(current_user):
    rows = (
        db.session.query(FudoProduct, Product.id, Product.name)
        .outerjoin(ProductVariant, ProductVariant.fudo_product_id == FudoProduct.fudo_id)
        .outerjoin(Product, Product.id == ProductVariant.product_id)
        .order_by(FudoProduct.name)
        .all()
    )
    return jsonify({'products': [
        {**fudo.to_dict(), 'product_id': product_id, 'product_name': product_name}
        for fudo, product_id, product_name in rows
    ]}), 200


def _refresh_active(product):
    """Un Producto vinculado a Fudo está activo si tiene alguna variante activa."""
    db.session.flush()
    product.is_active = product.variants.filter_by(is_active=True).count() > 0


@bp.route('/<int:product_id>/variants/attach', methods=['POST'])
@token_required
@module_required('Products')
def attach_fudo_variant(current_user, product_id):
    product = Product.query.get_or_404(product_id)
    data = json_object()
    if data is None:
        return _bad_body()
    fudo_id = data.get('fudo_product_id')
    if not isinstance(fudo_id, str) or not fudo_id.strip():
        return jsonify({'error': 'fudo_product_id es requerido'}), 400
    fudo = db.session.get(FudoProduct, fudo_id.strip())
    if fudo is None:
        return jsonify({'error': 'Producto de Fudo no encontrado'}), 404

    variant = ProductVariant.query.filter_by(fudo_product_id=fudo.fudo_id).first()
    if variant is not None and variant.product_id == product.id:
        return jsonify({'error': 'Ese producto de Fudo ya está en este producto'}), 409
    if variant is None:
        db.session.add(ProductVariant(
            product_id=product.id, name=(fudo.name or 'Sin nombre')[:100], price=fudo.price,
            fudo_product_id=fudo.fudo_id, is_active=bool(fudo.is_active),
            fudo_status='ok' if fudo.is_active else 'inactive',
        ))
    else:
        source = db.session.get(Product, variant.product_id)
        variant.product_id = product.id
        _refresh_active(source)
    _refresh_active(product)
    db.session.commit()
    return jsonify(product_detail(product, _include_cost(current_user))), 200


@bp.route('/<int:product_id>/variants/<int:variant_id>/detach', methods=['POST'])
@token_required
@module_required('Products')
def detach_variant(current_user, product_id, variant_id):
    product = Product.query.get_or_404(product_id)
    variant = ProductVariant.query.filter_by(id=variant_id, product_id=product_id).first_or_404()
    if not variant.fudo_product_id:
        return jsonify({'error': 'Solo se pueden separar variantes vinculadas a Fudo'}), 409
    if product.variants.count() == 1:
        return jsonify({'error': 'Es la única variante del producto'}), 409

    new_product = Product(name=variant.name[:200], category_id=product.category_id, is_active=variant.is_active)
    db.session.add(new_product)
    db.session.flush()
    variant.product_id = new_product.id
    _refresh_active(product)
    db.session.commit()
    return jsonify(product_detail(new_product, _include_cost(current_user))), 201


# ==================== COMPONENTES (combos) ====================

def _variant_label(variant):
    return f'{variant.product.name} — {variant.name}'


def _components_payload(product_id):
    variants = ProductVariant.query.filter_by(product_id=product_id, is_active=True).order_by(ProductVariant.name).all()
    variant_ids = [v.id for v in variants]
    components = ProductComponent.query.filter(ProductComponent.variant_id.in_(variant_ids),
                                               ProductComponent.is_active.is_(True)).order_by(ProductComponent.id).all()
    return {
        'variants': [{'id': v.id, 'name': v.name} for v in variants],
        'components': [{'id': c.id, 'variant_id': c.variant_id, 'component_variant_id': c.component_variant_id,
                        'component_label': _variant_label(c.component_variant), 'quantity': float(c.quantity)}
                       for c in components],
    }


@bp.route('/variants/search', methods=['GET'])
@token_required
@module_required('Products')
def search_variants(current_user):
    """Variantes activas cuyo producto o variante contiene `q` (máx. 20), para elegir componentes."""
    q = (request.args.get('q') or '').strip()
    query = ProductVariant.query.join(Product, ProductVariant.product_id == Product.id).filter(
        ProductVariant.is_active.is_(True), Product.is_active.is_(True))
    if q:
        like = f'%{q}%'
        query = query.filter(db.or_(Product.name.ilike(like), ProductVariant.name.ilike(like)))
    variants = query.order_by(Product.name, ProductVariant.name).limit(20).all()
    return jsonify([{'id': v.id, 'label': _variant_label(v)} for v in variants]), 200


@bp.route('/<int:product_id>/components', methods=['GET'])
@token_required
@module_required('Products')
def get_components(current_user, product_id):
    Product.query.get_or_404(product_id)
    return jsonify(_components_payload(product_id)), 200


@bp.route('/<int:product_id>/components', methods=['PUT'])
@token_required
@module_required('Products')
def save_components(current_user, product_id):
    """Estado completo de los componentes del producto; lo que no viene se desactiva (no se borra)."""
    Product.query.get_or_404(product_id)
    data = json_object()
    if data is None or not isinstance(data.get('components'), list):
        return _bad_body()
    own_ids = {v.id for v in ProductVariant.query.filter_by(product_id=product_id).all()}
    wanted = {}
    try:
        for index, raw in enumerate(data['components'], start=1):
            row = f'Componente {index}'
            if not isinstance(raw, dict):
                raise ValueError(f'{row}: formato inválido')
            variant_id, component_id = raw.get('variant_id'), raw.get('component_variant_id')
            if not isinstance(variant_id, int) or isinstance(variant_id, bool) or variant_id not in own_ids:
                raise ValueError(f'{row}: la variante del combo no es de este producto')
            if component_id == variant_id:
                raise ValueError(f'{row}: un producto no puede ser componente de sí mismo')
            if (not isinstance(component_id, int) or isinstance(component_id, bool)
                    or db.session.get(ProductVariant, component_id) is None):
                raise ValueError(f'{row}: componente inexistente')
            if (variant_id, component_id) in wanted:
                raise ValueError(f'{row}: ese componente ya está cargado para la misma variante')
            quantity = parse_decimal(raw.get('quantity'), f'{row}: la cantidad', maximum=MAX_STOCK)
            if quantity <= 0:
                raise ValueError(f'{row}: la cantidad tiene que ser mayor a 0')
            wanted[(variant_id, component_id)] = quantity
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    now = datetime.utcnow()
    current = {(c.variant_id, c.component_variant_id): c
               for c in ProductComponent.query.filter(ProductComponent.variant_id.in_(own_ids)).all()}
    for pair, quantity in wanted.items():
        component = current.get(pair) or ProductComponent(variant_id=pair[0], component_variant_id=pair[1])
        if component.id is None or not component.is_active or component.quantity != quantity:
            component.quantity, component.is_active = quantity, True
            component.updated_by, component.updated_at = current_user.id, now
            db.session.add(component)
    for pair, component in current.items():
        if pair not in wanted and component.is_active:
            component.is_active = False
            component.updated_by, component.updated_at = current_user.id, now
    db.session.commit()
    return jsonify(_components_payload(product_id)), 200
