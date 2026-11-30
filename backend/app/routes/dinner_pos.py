"""Seña de la cena Magnolia en el POS: buscar la reserva y aplicarla a la venta (quien cobra)."""
from flask import Blueprint, jsonify, request

from app.routes.pos_sales import _body, _respond
from app.services.dinner import pos_deposit
from app.utils.decorators import module_required
from app.utils.jwt_utils import token_required

bp = Blueprint('dinner_pos', __name__, url_prefix='/api/v1/dinner/pos')


@bp.route('/reservations', methods=['GET'])
@token_required
@module_required('POS', 'Cobrar')
def search_reservations(current_user):
    return jsonify(pos_deposit.search(request.args.get('q')))


@bp.route('/sales/<int:sale_id>/deposit', methods=['POST'])
@token_required
@module_required('POS', 'Cobrar')
def apply_deposit(current_user, sale_id):
    return _respond(lambda: pos_deposit.apply(current_user, sale_id, _body().get('reservation_id')))
