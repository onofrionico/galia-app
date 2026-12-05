from flask import Blueprint, request, jsonify, current_app
import jwt
from datetime import datetime, timedelta
from app.extensions import db
from app.models.user import User
from app.utils.jwt_utils import token_required
from app.utils.decorators import authenticated_only
from app.utils import rate_limit

bp = Blueprint('auth', __name__, url_prefix='/api/v1/auth')

LOGIN_SCOPE = 'auth_login_failed'


def _login_limits():
    """(intentos, ventana) si el límite de login está activo; None si no."""
    attempts = current_app.config.get('LOGIN_MAX_FAILED_ATTEMPTS') or 0
    window = current_app.config.get('LOGIN_FAILED_WINDOW_SECONDS') or 0
    if attempts <= 0 or window <= 0 or not rate_limit.enabled():
        return None
    return attempts, window


@bp.route('/login', methods=['POST'])
def login():
    limits = _login_limits()
    if limits:
        retry = rate_limit.retry_after(LOGIN_SCOPE, *limits)
        if retry:
            minutes = max(1, round(retry / 60))
            return rate_limit.too_many_requests(
                retry, f'Demasiados intentos fallidos. Probá de nuevo en {minutes} min.')

    data = request.get_json(silent=True)
    
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'error': 'Email y contraseña son requeridos'}), 400
    
    user = User.query.filter_by(email=data['email']).first()
    
    if not user or not user.check_password(data['password']):
        # Solo cuentan los fallidos: en el local todos entran desde la misma IP.
        if limits:
            rate_limit.register_hit(LOGIN_SCOPE, limits[1])
        return jsonify({'error': 'Credenciales inválidas'}), 401
    
    if not user.is_active:
        return jsonify({'error': 'Usuario inactivo'}), 403
    
    token = jwt.encode({
        'user_id': user.id,
        'email': user.email,
        'exp': datetime.utcnow() + timedelta(days=7)
    }, current_app.config['SECRET_KEY'], algorithm='HS256')
    
    return jsonify({
        'message': 'Login exitoso',
        'token': token,
        'user': user.to_dict()
    }), 200

@bp.route('/logout', methods=['POST'])
@token_required
@authenticated_only
def logout(current_user):
    return jsonify({'message': 'Logout exitoso'}), 200

@bp.route('/me', methods=['GET'])
@token_required
@authenticated_only
def get_current_user(current_user):
    return jsonify({'user': current_user.to_dict()}), 200
