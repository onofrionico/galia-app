"""API interna de la cena Magnolia (módulo Eventos): resumen, cocina, reservas y menú."""
from flask import Blueprint, jsonify, request

from app.extensions import db
from app.services.dinner import admin, editions, event_cash, invites, manual, reservations
from app.services.pos.errors import PosError
from app.utils.decorators import module_required
from app.utils.jwt_utils import token_required

bp = Blueprint('dinner_admin', __name__, url_prefix='/api/v1/dinner')


@bp.errorhandler(PosError)
def _error(exc):
    db.session.rollback()
    return jsonify({'error': exc.message, **exc.extra}), exc.status


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _guard(f):
    """token + módulo Eventos, en ese orden."""
    return token_required(module_required('Eventos')(f))


def _slot_arg():
    value = request.args.get('slot_id')
    return int(value) if value and value.isdigit() else None


@bp.route('/series/<series>/editions', methods=['GET'])
@_guard
def list_editions(current_user, series):
    return jsonify(editions.list_editions(series))


@bp.route('/series/<series>/editions', methods=['POST'])
@_guard
def create_edition(current_user, series):
    return jsonify(admin.event_detail(editions.create_edition(current_user, series, _body()))), 201


@bp.route('/events/<slug>', methods=['GET'])
@_guard
def get_event(current_user, slug):
    return jsonify(admin.event_detail(reservations.get_event(slug)))


@bp.route('/events/<slug>', methods=['PUT'])
@_guard
def update_event(current_user, slug):
    event = admin.update_event(current_user, reservations.get_event(slug), _body())
    return jsonify(admin.event_detail(event))


@bp.route('/events/<slug>/cash', methods=['GET'])
@_guard
def event_cash_summary(current_user, slug):
    return jsonify(event_cash.summary(reservations.get_event(slug)))


@bp.route('/events/<slug>/kitchen', methods=['GET'])
@_guard
def kitchen(current_user, slug):
    return jsonify(admin.kitchen(reservations.get_event(slug), _slot_arg()))


@bp.route('/events/<slug>/reservations', methods=['GET'])
@_guard
def list_reservations(current_user, slug):
    return jsonify(admin.list_reservations(reservations.get_event(slug), request.args.get('status') or None,
                                           _slot_arg()))


@bp.route('/events/<slug>/reservations', methods=['POST'])
@_guard
def create_reservation(current_user, slug):
    """Reserva cargada a mano (WhatsApp, teléfono, en persona)."""
    reservation = manual.create(current_user, reservations.get_event(slug), _body())
    return jsonify(admin.reservation_dict(reservation)), 201


@bp.route('/events/<slug>/loyalty-invites', methods=['GET'])
@_guard
def loyalty_invites(current_user, slug):
    return jsonify(invites.summary(reservations.get_event(slug)))


@bp.route('/events/<slug>/loyalty-invites', methods=['POST'])
@_guard
def send_loyalty_invites(current_user, slug):
    return jsonify(invites.send(current_user, reservations.get_event(slug)))


@bp.route('/reservations/<int:reservation_id>/cancel', methods=['POST'])
@_guard
def cancel_reservation(current_user, reservation_id):
    body = _body()
    return jsonify(admin.reservation_dict(admin.cancel(current_user, reservation_id, body.get('reason'),
                                                       refund_deposit=body.get('refund_deposit'))))


@bp.route('/reservations/<int:reservation_id>/slot', methods=['POST'])
@_guard
def change_slot(current_user, reservation_id):
    body = _body()
    slot_id = body.get('slot_id')
    if not isinstance(slot_id, int) or isinstance(slot_id, bool):
        return jsonify({'error': 'Elegí el horario nuevo'}), 400
    return jsonify(admin.reservation_dict(admin.change_slot(current_user, reservation_id, slot_id,
                                                            notify=body.get('notify', True) is not False)))


@bp.route('/reservations/<int:reservation_id>/resend-email', methods=['POST'])
@_guard
def resend_email(current_user, reservation_id):
    return jsonify(admin.reservation_dict(admin.resend_email(current_user, reservation_id)))


@bp.route('/events/<slug>/options', methods=['POST'])
@_guard
def create_option(current_user, slug):
    option = admin.create_option(current_user, reservations.get_event(slug), _body())
    return jsonify(admin.option_dict(option)), 201


@bp.route('/options/<int:option_id>', methods=['PUT'])
@_guard
def update_option(current_user, option_id):
    return jsonify(admin.option_dict(admin.update_option(current_user, option_id, _body())))


@bp.route('/options/<int:option_id>', methods=['DELETE'])
@_guard
def delete_option(current_user, option_id):
    admin.delete_option(current_user, option_id)
    return jsonify({'ok': True})
