"""Configuración de medios de pago de Fudo para el arqueo. Permiso propio POSFudoMap (al principio, solo admin)."""
from flask import Blueprint, request

from app.routes.pos_cash import _body, _run
from app.services.pos import fudo_cash
from app.utils.decorators import module_required
from app.utils.jwt_utils import token_required

bp = Blueprint('fudo_payment_maps', __name__, url_prefix='/api/v1/pos/fudo-payment-maps')


@bp.route('', methods=['GET'])
@token_required
@module_required('POSFudoMap')
def list_maps(current_user):
    return _run(fudo_cash.list_maps)


@bp.route('', methods=['PUT'])
@token_required
@module_required('POSFudoMap')
def set_map(current_user):
    def action():
        body = _body()
        fudo_cash.set_map(current_user, body.get('fudo_name'), body.get('payment_method_id'))
        return fudo_cash.list_maps()
    return _run(action)


@bp.route('/register', methods=['PUT'])
@token_required
@module_required('POSFudoMap')
def set_register(current_user):
    def action():
        fudo_cash.set_receiving_register(current_user, _body().get('register_id'))
        return fudo_cash.list_maps()
    return _run(action)


@bp.route('/history', methods=['GET'])
@token_required
@module_required('POSFudoMap')
def history(current_user):
    return _run(lambda: {'events': fudo_cash.map_history()})
