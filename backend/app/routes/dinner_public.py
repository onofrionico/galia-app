"""API pública de la cena Magnolia (landing /magnolia de la carta). Sin login: nunca expone contactos."""
import logging
import re

from flask import Blueprint, current_app, jsonify, request

from app.extensions import db
from app.services.dinner import capacity, checkout, reservations
from app.services.dinner.errors import DinnerError
from app.services.mercadopago import MpRejected, MpUnavailable
from app.services.pos.errors import PosError
from app.utils import rate_limit as limiter
from app.utils.rate_limit import rate_limit

logger = logging.getLogger(__name__)

bp = Blueprint('dinner_public', __name__, url_prefix='/api/public/dinner')

HOURLY_SCOPE = 'dinner_reservation_hour'
PAYMENT_ID = re.compile(r'[0-9]{1,20}')


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@bp.errorhandler(PosError)
def _error(exc):
    db.session.rollback()
    return jsonify({'error': exc.message, **exc.extra}), exc.status


def _option(option):
    return {'id': option.id, 'name': option.name, 'description': option.description}


def event_dict(event):
    options = {'entrada': [], 'principal': [], 'infantil': []}
    for option in event.options:
        if option.is_active and option.course in options:
            options[option.course].append(_option(option))
    return {'slug': event.slug, 'name': event.name, 'description': event.description,
            'event_date': event.event_date.isoformat(), 'address': event.address, 'includes': event.includes or [],
            'drink_description': event.drink_description, 'menu_price': float(event.menu_price),
            'pairing_price': float(event.pairing_price), 'deposit_percent': event.deposit_percent,
            'kids_menu_price': float(event.kids_menu_price) if reservations.offers_kids_menu(event) else None,
            'hold_minutes': event.hold_minutes, 'reservations_open': reservations.is_open(event),
            'options': options, 'availability': capacity.availability(event)}


@bp.route('/<slug>', methods=['GET'])
@rate_limit(60)
def event_info(slug):
    event = reservations.get_event(slug)
    capacity.expire_holds(event)
    db.session.commit()
    return jsonify(event_dict(event))


@bp.route('/<slug>/reservations', methods=['POST'])
@rate_limit(10)
def create_reservation(slug):
    limited = limiter.enabled()
    per_hour = current_app.config.get('DINNER_RESERVATIONS_PER_IP_HOUR') or 0
    if limited and per_hour > 0:
        retry = limiter.retry_after(HOURLY_SCOPE, per_hour, 3600)
        if retry:
            return limiter.too_many_requests(retry, 'Hiciste muchas reservas seguidas, probá de nuevo más tarde')
    max_seats = (current_app.config.get('DINNER_MAX_PENDING_SEATS_PER_IP') or 0) if limited else 0
    reservation = reservations.create(slug, _body(), client_ip=limiter.client_ip(), max_pending_seats=max_seats)
    if limited and per_hour > 0:
        # Cuenta solo las creadas: un formulario con errores no gasta intentos.
        limiter.register_hit(HOURLY_SCOPE, 3600)
    return jsonify({'code': reservation.code, 'init_point': reservation.init_point,
                    'reservation': reservations.public_dict(reservation)}), 201


@bp.route('/reservations/<code>', methods=['GET'])
@rate_limit(30)
def reservation_status(code):
    reservation = reservations.sync_from_mp(reservations.by_code(code))
    return jsonify(reservations.public_dict(reservation))


@bp.route('/mp-notify', methods=['POST'])
@rate_limit(120)
def mp_notify():
    """Aviso de pago de Mercado Pago (notification_url). No confía en el cuerpo: consulta el pago a la API."""
    payload = _body()
    topic = str(payload.get('type') or payload.get('topic') or request.args.get('type')
                or request.args.get('topic') or '')
    payment_id = request.args.get('data.id') or request.args.get('id') or (payload.get('data') or {}).get('id')
    payment_id = str(payment_id or '').strip()
    # Los ids de pago de Mercado Pago son numéricos: cualquier otra cosa no se consulta (ni arma otra URL).
    if topic != 'payment' or not PAYMENT_ID.fullmatch(payment_id):
        return jsonify({'ok': True}), 200
    try:
        reservations.apply_payment(checkout.client().get_payment(payment_id))
    except (MpUnavailable, MpRejected, PosError):
        db.session.rollback()
        logger.warning('Aviso de pago %s no aplicado', payment_id, exc_info=True)
    except Exception:
        db.session.rollback()
        logger.exception('Error procesando el aviso de pago %s', payment_id)
    return jsonify({'ok': True}), 200
