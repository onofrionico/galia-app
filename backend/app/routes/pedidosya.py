"""PedidosYa: avisos del middleware (Plugin API) y configuración desde el admin.

Rutas del Plugin API (base URL que se le pasa a PedidosYa: https://<backend>/api/v1/pedidosya/plugin):
- POST /order/<remote_id>: pedido nuevo (Order Dispatch).
- PUT  /remoteId/<remote_id>/remoteOrder/<remote_order_id>/posOrderStatus: cambio de estado (cancelación).
⚠️ Confirmar paths y respuesta contra el esquema oficial al tener acceso a staging.
"""
import logging
from datetime import datetime

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import PaymentMethod, PedidosYaEvent, PedidosYaProductMap, ProductVariant, User
from app.services.pedidosya import orders, parsing, pgp
from app.services.pedidosya import settings as py_settings
from app.services.pos.errors import PosError
from app.utils.decorators import admin_required
from app.utils.jwt_utils import token_required
from app.utils.validation import clean_str, json_object

logger = logging.getLogger(__name__)
bp = Blueprint('pedidosya', __name__, url_prefix='/api/v1/pedidosya')


# Plugin API (lo llama PedidosYa)

def _check_caller(remote_id):
    settings = py_settings.get_settings()
    if not py_settings.verify_request(settings, request.headers.get('Authorization', '')):
        logger.warning('Aviso de PedidosYa con firma inválida (local %s)', remote_id)
        return None, (jsonify({'error': 'unauthorized'}), 401)
    if settings.remote_id != remote_id:
        return None, (jsonify({'error': 'unknown remoteId'}), 404)
    return settings, None


def _save_event(kind, payload, status=None):
    event = PedidosYaEvent(kind=kind, payload=payload, status=status, received_at=datetime.utcnow())
    db.session.add(event)
    db.session.flush()
    return event


def _record_failure(kind, payload, token, error):
    """Deja el aviso guardado con el error, aunque el procesamiento haya hecho rollback."""
    db.session.rollback()
    event = PedidosYaEvent(kind=kind, payload=payload, order_token=(token or '')[:80] or None,
                           received_at=datetime.utcnow(), error=str(error)[:500])
    db.session.add(event)
    db.session.commit()


def _process(kind, payload, token, action):
    try:
        result = action()
        db.session.commit()
        return result, None
    except parsing.InvalidPayload as exc:
        _record_failure(kind, payload, token, exc)
        return None, (jsonify({'error': str(exc)}), 400)
    except orders.NotConfigured as exc:
        _record_failure(kind, payload, token, exc)
        return None, (jsonify({'error': str(exc)}), 503)
    except PosError as exc:
        _record_failure(kind, payload, token, exc.message)
        return None, (jsonify({'error': exc.message}), 409)
    except IntegrityError:
        # Otro aviso del mismo pedido ganó la carrera: el pedido ya está.
        db.session.rollback()
        return 'duplicate', None
    except Exception as exc:
        logger.exception('Error procesando un aviso de PedidosYa (%s)', kind)
        _record_failure(kind, payload, token, f'Error interno: {exc.__class__.__name__}')
        return None, (jsonify({'error': 'internal error'}), 500)


@bp.route('/plugin/order/<remote_id>', methods=['POST'])
def dispatch_order(remote_id):
    settings, error = _check_caller(remote_id)
    if error:
        return error
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'invalid body'}), 400
    order = payload.get('order') if isinstance(payload.get('order'), dict) else payload
    token = str(order.get('token') or '')
    if not settings.enabled:
        _record_failure('order', payload, token, 'La integración está apagada')
        return jsonify({'error': 'integration disabled'}), 503

    def action():
        event = _save_event('order', payload)
        return orders.handle_order(event)

    sale, error = _process('order', payload, token, action)
    if error:
        return error
    # remoteOrderId: el id con el que PedidosYa nos va a nombrar el pedido en los avisos siguientes (su token).
    return jsonify({'remoteResponse': {'remoteOrderId': token}}), 200


@bp.route('/plugin/remoteId/<remote_id>/remoteOrder/<remote_order_id>/posOrderStatus', methods=['PUT'])
def order_status(remote_id, remote_order_id):
    settings, error = _check_caller(remote_id)
    if error:
        return error
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'invalid body'}), 400

    def action():
        event = _save_event('status', payload)
        if not settings.enabled:
            event.error = 'La integración está apagada'
            return None
        return orders.handle_status(event, remote_order_id)

    _result, error = _process('status', payload, remote_order_id, action)
    if error:
        return error
    return jsonify({'ok': True}), 200


# Configuración (admin)

@bp.route('/settings', methods=['GET'])
@token_required
@admin_required
def get_settings(current_user):
    return jsonify(py_settings.to_dict(py_settings.get_settings()))


def _optional_id(data, key, model, label):
    value = data[key]
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or db.session.get(model, value) is None:
        raise ValueError(f'{label} no existe')
    return value


@bp.route('/settings', methods=['PUT'])
@token_required
@admin_required
def put_settings(current_user):
    data = json_object()
    if data is None:
        return jsonify({'error': 'Datos inválidos'}), 400
    try:
        settings = py_settings.get_or_create_settings()
        if 'enabled' in data:
            if not isinstance(data['enabled'], bool):
                raise ValueError('El interruptor es inválido')
            settings.enabled = data['enabled']
        if 'remote_id' in data:
            settings.remote_id = clean_str(data['remote_id'], 80)
        if 'webhook_secret' in data:
            secret = clean_str(data['webhook_secret'], 500)
            settings.webhook_secret = py_settings.encrypt(secret) if secret else None
        if 'middleware_username' in data:
            settings.middleware_username = clean_str(data['middleware_username'], 120)
        if 'middleware_password' in data:
            password = clean_str(data['middleware_password'], 500)
            settings.middleware_password = py_settings.encrypt(password) if password else None
        if 'operator_user_id' in data:
            settings.operator_user_id = _optional_id(data, 'operator_user_id', User, 'El usuario')
        if 'online_payment_method_id' in data:
            settings.online_payment_method_id = _optional_id(data, 'online_payment_method_id', PaymentMethod,
                                                             'El medio de pago online')
        if 'cash_payment_method_id' in data:
            settings.cash_payment_method_id = _optional_id(data, 'cash_payment_method_id', PaymentMethod,
                                                           'El medio de pago en efectivo')
        if settings.operator_user_id is None:
            # Los pedidos entran a nombre de quien configura, salvo que elija otro usuario.
            settings.operator_user_id = current_user.id
        if settings.enabled and py_settings.missing(settings):
            raise ValueError('Para prender la integración falta: ' + ', '.join(py_settings.missing(settings)))
        settings.updated_at = datetime.utcnow()
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 400
    return jsonify(py_settings.to_dict(settings))


@bp.route('/pgp-key', methods=['POST'])
@token_required
@admin_required
def generate_pgp_key(current_user):
    """Genera el par de claves PGP. Si ya hay una, pide confirmar con {"replace": true}."""
    data = json_object() or {}
    settings = py_settings.get_or_create_settings()
    if settings.pgp_private_key and data.get('replace') is not True:
        db.session.rollback()
        return jsonify({'error': 'Ya hay una clave. Si generás otra, la anterior deja de servir para descifrar.'}), 409
    pgp.generate(settings, email=clean_str(data.get('email'), 120))
    settings.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify(py_settings.to_dict(settings))


@bp.route('/credential', methods=['POST'])
@token_required
@admin_required
def decrypt_credential(current_user):
    """Descifra el mensaje con la credencial que mandó PedidosYa y, si reconoce usuario y contraseña, los guarda."""
    data = json_object() or {}
    settings = py_settings.get_settings()
    try:
        text = pgp.decrypt(settings, data.get('message'))
    except pgp.PgpError as exc:
        return jsonify({'error': str(exc)}), 400
    found = pgp.find_credential(text)
    if found:
        settings.middleware_username = found[0][:120]
        settings.middleware_password = py_settings.encrypt(found[1])
        settings.updated_at = datetime.utcnow()
        db.session.commit()
    return jsonify({'text': text, 'saved': bool(found), 'settings': py_settings.to_dict(settings)})


def _map_to_dict(mapping):
    variant = mapping.variant
    return {'id': mapping.id, 'pedidosya_code': mapping.pedidosya_code, 'pedidosya_name': mapping.pedidosya_name,
            'product_variant_id': mapping.product_variant_id,
            'product_name': variant.product.name if variant else None,
            'variant_name': variant.name if variant else None}


@bp.route('/product-maps', methods=['GET'])
@token_required
@admin_required
def list_maps(current_user):
    maps = PedidosYaProductMap.query.order_by(PedidosYaProductMap.pedidosya_code).all()
    return jsonify([_map_to_dict(m) for m in maps])


@bp.route('/product-maps', methods=['PUT'])
@token_required
@admin_required
def put_map(current_user):
    """Crea o cambia el mapeo de un producto de PedidosYa (por código) a una variante de Galia."""
    data = json_object() or {}
    code = clean_str(data.get('pedidosya_code'), 120)
    variant_id = data.get('product_variant_id')
    if not code:
        return jsonify({'error': 'Indicá el código del producto en PedidosYa'}), 400
    if isinstance(variant_id, bool) or not isinstance(variant_id, int) or db.session.get(ProductVariant, variant_id) is None:
        return jsonify({'error': 'El producto de Galia no existe'}), 400
    mapping = PedidosYaProductMap.query.filter_by(pedidosya_code=code).first()
    if mapping is None:
        mapping = PedidosYaProductMap(pedidosya_code=code)
        db.session.add(mapping)
    mapping.pedidosya_name = clean_str(data.get('pedidosya_name'), 200) or mapping.pedidosya_name
    mapping.product_variant_id = variant_id
    mapping.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify(_map_to_dict(mapping))


@bp.route('/product-maps/<int:map_id>', methods=['DELETE'])
@token_required
@admin_required
def delete_map(current_user, map_id):
    mapping = db.session.get(PedidosYaProductMap, map_id)
    if mapping is None:
        return jsonify({'error': 'El mapeo no existe'}), 404
    db.session.delete(mapping)
    db.session.commit()
    return jsonify({'ok': True})


@bp.route('/events', methods=['GET'])
@token_required
@admin_required
def list_events(current_user):
    """Últimos avisos recibidos, para ver qué llegó y qué falló."""
    events = PedidosYaEvent.query.order_by(PedidosYaEvent.id.desc()).limit(100).all()
    return jsonify([e.to_dict() for e in events])
