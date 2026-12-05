from flask import Blueprint, request, jsonify, current_app
import jwt
from sqlalchemy import func
from datetime import datetime, timedelta
from app.extensions import db
from app.models.user import User
from app.utils.jwt_utils import token_required
from app.utils.decorators import authenticated_only

bp = Blueprint('auth', __name__, url_prefix='/api/v1/auth')

@bp.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'error': 'Email y contraseña son requeridos'}), 400
    
    # Sin distinguir mayúsculas ni espacios: el teclado del celular suele poner mayúscula inicial o un espacio al final.
    email = str(data['email']).strip().lower()
    user = User.query.filter(func.lower(func.trim(User.email)) == email).first()
    
    if not user or not user.check_password(data['password']):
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

MIN_PASSWORD_LENGTH = 6

@bp.route('/change-password', methods=['POST'])
@token_required
@authenticated_only
def change_password(current_user):
    data = request.get_json() or {}
    current_password = data.get('current_password') or ''
    new_password = data.get('new_password') or ''

    if not current_user.check_password(current_password):
        return jsonify({'error': 'La contraseña actual es incorrecta'}), 400
    if len(new_password) < MIN_PASSWORD_LENGTH:
        return jsonify({'error': f'La nueva contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres'}), 400

    current_user.set_password(new_password)
    db.session.commit()
    return jsonify({'message': 'Contraseña actualizada'}), 200
