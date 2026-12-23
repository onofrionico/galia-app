"""API pública de "Mis cafecitos" (carta digital). Autenticación de clientes, nunca de empleados."""
from datetime import datetime

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models.loyalty import Customer, LoyaltyMovement, LoyaltySettings, Reward
from app.services.loyalty import customer_auth, email_login, schedule, wallet
from app.services.loyalty.customer_auth import customer_required, issue_customer_token
from app.services.loyalty.errors import LoyaltyError
from app.utils.rate_limit import rate_limit

bp = Blueprint('loyalty_public', __name__, url_prefix='/api/public/loyalty')

LABELS = {'earn': 'compra', 'earn_reversal': 'compra anulada', 'redeem_reversal': 'canje anulado',
          'adjustment': 'ajuste', 'welcome': 'regalo de bienvenida'}


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _me(customer):
    return {'first_name': customer.first_name, 'last_name': customer.last_name, 'email': customer.email,
            'phone': customer.phone, 'balance': wallet.balance(customer.id), 'qr_token': customer.qr_token,
            'show_qr': LoyaltySettings.get().show_qr,
            'promo_opt_in': customer.promo_opt_in_at is not None,
            'birth_date': customer.birth_date.isoformat() if customer.birth_date else None,
            'referral_source': customer.referral_source, 'signup_method': customer.signup_method,
            'profile_complete': customer.birth_date is not None and customer.referral_source is not None}


def _new_customer(body, **fields):
    """Alta de cliente con su regalo de bienvenida (si está activo). El commit lo hace la ruta."""
    welcome = LoyaltySettings.get().welcome_cafecitos  # antes del alta: get() puede hacer commit
    now = datetime.utcnow()
    customer = Customer(terms_accepted_at=now, promo_opt_in_at=now if body.get('promo_opt_in') is True else None,
                        **fields)
    db.session.add(customer)
    wallet.grant_welcome(customer, welcome)
    return customer


@bp.errorhandler(LoyaltyError)
def _loyalty_error(exc):
    db.session.rollback()
    return jsonify({'error': exc.message, **exc.extra}), exc.status


@bp.route('/auth/google', methods=['POST'])
@rate_limit(10)
def google_login():
    body = _body()
    info = customer_auth.verify_google_credential(body.get('credential'))
    customer = Customer.query.filter_by(google_sub=info['sub']).first()
    if customer is None and info.get('email'):
        # Ya se había registrado con ese mail (código por correo): es la misma persona, se vincula su Google.
        customer = email_login.find_customer(info['email'].strip().lower())
        if customer is not None and customer.google_sub is None:
            customer.google_sub = info['sub']
            db.session.commit()
        elif customer is not None:
            customer = None
    if customer is not None:
        return jsonify({'token': issue_customer_token(customer), 'customer': _me(customer)}), 200
    if body.get('accept_terms') is not True:
        return jsonify({'needs_terms': True, 'first_name': info.get('given_name'),
                        'last_name': info.get('family_name')}), 409
    profile = email_login.parse_profile(body)
    profile.pop('first_name', None)
    profile.pop('last_name', None)
    customer = _new_customer(body, google_sub=info['sub'], email=info.get('email'), first_name=info.get('given_name'),
                             last_name=info.get('family_name'), signup_method='google', **profile)
    db.session.commit()
    return jsonify({'token': issue_customer_token(customer), 'customer': _me(customer)}), 201


@bp.route('/auth/email/code', methods=['POST'])
@rate_limit(5)
def email_code():
    email = email_login.send_code(_body().get('email'))
    return jsonify({'sent': True, 'email': email})


@bp.route('/auth/email/verify', methods=['POST'])
@rate_limit(20)
def email_verify():
    body = _body()
    email, code = email_login.check_code(body.get('email'), body.get('code'))
    customer = email_login.find_customer(email)
    if customer is not None:
        email_login.mark_used(code)
        db.session.commit()
        return jsonify({'token': issue_customer_token(customer), 'customer': _me(customer)}), 200
    if body.get('accept_terms') is not True:
        return jsonify({'needs_terms': True, 'needs_name': True}), 409
    profile = email_login.parse_profile(body, require_name=True)
    customer = _new_customer(body, email=email, signup_method='email', **profile)
    email_login.mark_used(code)
    db.session.commit()
    return jsonify({'token': issue_customer_token(customer), 'customer': _me(customer)}), 201


@bp.route('/me', methods=['GET'])
@customer_required
def me(customer):
    return jsonify(_me(customer))


@bp.route('/me', methods=['PATCH'])
@customer_required
def update_me(customer):
    body = _body()
    profile = email_login.parse_profile(body)
    for key in ('first_name', 'last_name'):  # el nombre se puede corregir, no borrar
        if key in profile and profile[key] is None:
            profile.pop(key)
    for key, value in profile.items():
        setattr(customer, key, value)
    if 'promo_opt_in' in body:
        wants = body.get('promo_opt_in') is True
        if wants and customer.promo_opt_in_at is None:
            customer.promo_opt_in_at = datetime.utcnow()
        elif not wants:
            customer.promo_opt_in_at = None
    db.session.commit()
    return jsonify(_me(customer))


@bp.route('/me/movements', methods=['GET'])
@customer_required
def movements(customer):
    limit = min(max(request.args.get('limit', 50, type=int) or 50, 1), 200)
    rows = (LoyaltyMovement.query.filter_by(customer_id=customer.id)
            .order_by(LoyaltyMovement.created_at.desc(), LoyaltyMovement.id.desc()).limit(limit).all())
    return jsonify([{
        'date': m.created_at.date().isoformat(), 'kind': m.kind, 'amount': m.amount,
        'label': f'canje {m.reward.name}' if m.kind == 'redeem' and m.reward else LABELS.get(m.kind, 'canje'),
    } for m in rows])


@bp.route('/rewards', methods=['GET'])
def rewards():
    now = schedule.now_local()
    rows = Reward.query.filter_by(is_active=True).order_by(Reward.position, Reward.cost, Reward.id).all()
    return jsonify([{'name': r.name, 'cost': r.cost, 'schedule': schedule.label(r, now.date()),
                     'available_now': schedule.is_available(r, now)}
                    for r in schedule.visible_rewards(rows, now)])
