"""API de la pantalla de cocina (/cocina) y de la entrega de lo listo (camarero y caja)."""
import logging

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import DataError, IntegrityError

from app.extensions import db
from app.services.kitchen import service
from app.services.pos.errors import PosError
from app.utils.decorators import module_required
from app.utils.jwt_utils import token_required

logger = logging.getLogger(__name__)
bp = Blueprint('kitchen', __name__, url_prefix='/api/v1/kitchen')


def _run(action):
    try:
        payload = action()
    except PosError as exc:
        db.session.rollback()
        return jsonify({'error': exc.message, **exc.extra}), exc.status
    except ValueError as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 400
    except (IntegrityError, DataError):
        db.session.rollback()
        return jsonify({'error': 'Otra pantalla cambió la comanda al mismo tiempo, probá de nuevo'}), 409
    except Exception:
        db.session.rollback()
        logger.exception('Error inesperado en la pantalla de cocina')
        return jsonify({'error': 'Error interno, probá de nuevo'}), 500
    return jsonify(payload), 200


def _ticket(ticket):
    return service.ticket_to_dict(ticket)


@bp.route('/stations', methods=['GET'])
@token_required
@module_required('Cocina')
def stations(current_user):
    return _run(lambda: {'stations': [s.to_dict() for s in service.screen_stations()]})


@bp.route('/stations/<int:station_id>/board', methods=['GET'])
@token_required
@module_required('Cocina')
def board(current_user, station_id):
    # ?solo_mirar=1: ver la pantalla sin que cuente como la pantalla conectada de la estación (no escribe nada).
    watch_only = request.args.get('solo_mirar', '').lower() in ('1', 'true', 'si', 'sí')
    return _run(lambda: service.board(station_id, watch_only=watch_only))


@bp.route('/tickets/<int:ticket_id>/advance', methods=['POST'])
@token_required
@module_required('Cocina')
def advance_ticket(current_user, ticket_id):
    return _run(lambda: _ticket(service.advance_ticket(current_user, ticket_id)))


@bp.route('/tickets/<int:ticket_id>/back', methods=['POST'])
@token_required
@module_required('Cocina')
def back_ticket(current_user, ticket_id):
    return _run(lambda: _ticket(service.back_ticket(current_user, ticket_id)))


@bp.route('/tickets/<int:ticket_id>/ack', methods=['POST'])
@token_required
@module_required('Cocina')
def ack(current_user, ticket_id):
    return _run(lambda: _ticket(service.ack(current_user, ticket_id)))


@bp.route('/items/<int:item_id>/advance', methods=['POST'])
@token_required
@module_required('Cocina')
def advance_item(current_user, item_id):
    return _run(lambda: _ticket(service.advance_item(current_user, item_id)))


@bp.route('/items/<int:item_id>/back', methods=['POST'])
@token_required
@module_required('Cocina')
def back_item(current_user, item_id):
    return _run(lambda: _ticket(service.back_item(current_user, item_id)))


@bp.route('/ready', methods=['GET'])
@token_required
@module_required('POS', 'Camarero')
def ready(current_user):
    return _run(service.ready_list)


@bp.route('/tickets/<int:ticket_id>/deliver', methods=['POST'])
@token_required
@module_required('POS', 'Camarero')
def deliver_ticket(current_user, ticket_id):
    return _run(lambda: _ticket(service.deliver_ticket(current_user, ticket_id)))


@bp.route('/sales/<int:sale_id>/deliver', methods=['POST'])
@token_required
@module_required('POS', 'Camarero')
def deliver_sale(current_user, sale_id):
    return _run(lambda: {'tickets': [_ticket(t) for t in service.deliver_sale(current_user, sale_id)]})
