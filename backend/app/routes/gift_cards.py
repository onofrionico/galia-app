"""API de gift cards: tandas, habilitación con monto y anulación (módulo GiftCards); saldo y cobro en caja
(POS o Cobrar)."""
from flask import Blueprint, jsonify, request

from app.extensions import db
from app.routes.fiscal import _issued
from app.routes.pos_sales import _body, _respond
from app.services.gift_cards import cards, invoicing, payments
from app.services.pos.errors import PosError
from app.utils.decorators import module_required
from app.utils.jwt_utils import token_required

bp = Blueprint('gift_cards', __name__, url_prefix='/api/v1/gift-cards')


@bp.errorhandler(PosError)
def _gift_card_error(exc):
    db.session.rollback()
    return jsonify({'error': exc.message, **exc.extra}), exc.status


def _guard(f):
    """token + módulo GiftCards, en ese orden."""
    return token_required(module_required('GiftCards')(f))


@bp.route('/batches', methods=['GET'])
@_guard
def list_batches(current_user):
    return jsonify(cards.list_batches())


@bp.route('/summary', methods=['GET'])
@_guard
def summary(current_user):
    return jsonify(cards.totals())


@bp.route('/batches', methods=['POST'])
@_guard
def create_batch(current_user):
    batch = cards.create_batch(current_user, _body())
    return jsonify(cards.batch_detail(batch.id)), 201


@bp.route('/batches/<int:batch_id>', methods=['GET'])
@_guard
def get_batch(current_user, batch_id):
    return jsonify(cards.batch_detail(batch_id))


@bp.route('/sale-methods', methods=['GET'])
@_guard
def sale_methods(current_user):
    return jsonify({'payment_methods': cards.sale_methods()})


@bp.route('/<int:card_id>', methods=['GET'])
@_guard
def get_card(current_user, card_id):
    return jsonify(cards.card_detail(card_id))


@bp.route('/<int:card_id>/activate', methods=['POST'])
@_guard
def activate(current_user, card_id):
    card = cards.activate(current_user, card_id, _body())
    return jsonify(cards.card_detail(card.id))


@bp.route('/<int:card_id>/void', methods=['POST'])
@_guard
def void(current_user, card_id):
    card = cards.void(current_user, card_id, _body().get('reason'))
    return jsonify(cards.card_detail(card.id))


@bp.route('/<int:card_id>/invoice-preview', methods=['GET'])
@_guard
def invoice_preview(current_user, card_id):
    data = invoicing.preview(card_id)
    db.session.commit()
    return jsonify(data)


@bp.route('/<int:card_id>/invoice', methods=['POST'])
@_guard
def invoice(current_user, card_id):
    """Factura la venta de la gift card (201 autorizada, 202 sin confirmar, 409 rechazada)."""
    body = _body()
    return _issued(lambda: invoicing.issue(current_user, card_id, body.get('customer'),
                                           print_ticket=body.get('print') is not False))


@bp.route('/lookup', methods=['GET'])
@token_required
@module_required('GiftCards', 'POS', 'Cobrar')
def lookup(current_user):
    return jsonify(cards.lookup(request.args.get('code')))


@bp.route('/pos-sales/<int:sale_id>/pay', methods=['POST'])
@token_required
@module_required('POS', 'Cobrar')
def pay(current_user, sale_id):
    body = _body()
    return _respond(lambda: payments.pay_with_gift_card(current_user, sale_id, body.get('code'), body.get('amount'),
                                                        body.get('client_request_id')))
