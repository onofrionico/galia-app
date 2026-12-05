from flask import Blueprint, request, jsonify
from datetime import datetime, date
from app.extensions import db
from app.models.employee import Employee
from app.models.user import User
from app.models.job_position import JobPosition
from app.models.employee_job_history import EmployeeJobHistory
from app.models.shift import Shift
from app.utils.decorators import module_required, authenticated_only, admin_required
from app.utils.jwt_utils import token_required

bp = Blueprint('employees', __name__, url_prefix='/api/v1/employees')


def _normalize_email(value):
    # El login no distingue mayúsculas ni espacios: el email se guarda igual para que no haya duplicados.
    return str(value or '').strip().lower()

@bp.route('', methods=['GET'])
@token_required
@authenticated_only
def get_employees(current_user):
    if current_user.role != 'admin':
        employee = Employee.query.filter_by(user_id=current_user.id).first()
        if not employee:
            return jsonify({'error': 'Empleado no encontrado'}), 404
        return jsonify([employee.to_dict(include_sensitive=True)]), 200
    
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    job_position_id = request.args.get('job_position_id', '')
    hire_date_from = request.args.get('hire_date_from', '')
    hire_date_to = request.args.get('hire_date_to', '')
    include_inactive = request.args.get('include_inactive', 'false').lower() == 'true'
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 10, type=int)
    
    query = Employee.query.join(User, Employee.user_id == User.id)
    
    # Por defecto, filtrar empleados inactivos
    if not include_inactive and not status:
        query = query.filter(Employee.status == 'activo')
    
    if search:
        search_filter = f'%{search}%'
        query = query.filter(
            db.or_(
                Employee.first_name.ilike(search_filter),
                Employee.last_name.ilike(search_filter),
                Employee.dni.ilike(search_filter),
                User.email.ilike(search_filter)
            )
        )
    
    # Si se especifica un status, usarlo (tiene prioridad sobre include_inactive)
    if status:
        query = query.filter(Employee.status == status)
    elif include_inactive:
        # Si include_inactive es True y no hay status, mostrar todos
        pass
    
    if job_position_id:
        query = query.filter(Employee.current_job_position_id == int(job_position_id))
    
    if hire_date_from:
        query = query.filter(Employee.hire_date >= datetime.strptime(hire_date_from, '%Y-%m-%d').date())
    
    if hire_date_to:
        query = query.filter(Employee.hire_date <= datetime.strptime(hire_date_to, '%Y-%m-%d').date())
    
    total = query.count()
    employees = query.order_by(Employee.created_at.desc()).paginate(page=page, per_page=limit, error_out=False)
    
    return jsonify({
        'employees': [emp.to_dict() for emp in employees.items],
        'total': total,
        'page': page,
        'limit': limit,
        'pages': employees.pages
    }), 200

@bp.route('/<int:employee_id>', methods=['GET'])
@token_required
@authenticated_only
def get_employee(current_user, employee_id):
    if current_user.role != 'admin':
        employee = Employee.query.filter_by(user_id=current_user.id).first()
        if not employee or employee.id != employee_id:
            return jsonify({'error': 'No autorizado'}), 403
    
    employee = Employee.query.get_or_404(employee_id)
    is_own_profile = current_user.employee and current_user.employee.id == employee_id
    include_sensitive = current_user.role == 'admin' or is_own_profile
    
    return jsonify(employee.to_dict(include_sensitive=include_sensitive, include_history=True)), 200

@bp.route('', methods=['POST'])
@token_required
@module_required('Employees')
def create_employee(current_user):
    try:
        print(f"[CREATE EMPLOYEE] Iniciando creación de empleado por usuario: {current_user.email}")
        data = request.get_json()
        print(f"[CREATE EMPLOYEE] Datos recibidos: {list(data.keys())}")
        
        required_fields = [
            'first_name', 'last_name', 'dni', 'email', 'hire_date', 'job_position_id', 'password'
        ]
        
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'Campo requerido: {field}'}), 400
        
        data['email'] = _normalize_email(data['email'])
        if User.query.filter_by(email=data['email']).first():
            return jsonify({'error': 'El email ya está registrado'}), 400
        
        if Employee.query.filter_by(dni=data['dni']).first():
            return jsonify({'error': 'El DNI ya está registrado'}), 400
        
        if data.get('cuil') and Employee.query.filter_by(cuil=data['cuil']).first():
            return jsonify({'error': 'El CUIL ya está registrado'}), 400
        
        try:
            hire_date = datetime.strptime(data['hire_date'], '%Y-%m-%d').date()
            birth_date = None
            if data.get('birth_date'):
                birth_date = datetime.strptime(data['birth_date'], '%Y-%m-%d').date()
                age = date.today().year - birth_date.year - ((date.today().month, date.today().day) < (birth_date.month, birth_date.day))
                if age < 18:
                    return jsonify({'error': 'El empleado debe tener al menos 18 años'}), 400
        except ValueError:
            return jsonify({'error': 'Formato de fecha inválido'}), 400
        
        job_position = JobPosition.query.get(data['job_position_id'])
        if not job_position:
            return jsonify({'error': 'Puesto de trabajo no encontrado'}), 404
        
        user = User(
            email=data['email'],
            role='employee',
            is_active=True
        )
        user.set_password(data['password'])
        db.session.add(user)
        db.session.flush()
        
        employee = Employee(
            user_id=user.id,
            first_name=data['first_name'],
            last_name=data['last_name'],
            dni=data['dni'],
            cuil=data.get('cuil') or None,
            birth_date=birth_date,
            phone=data.get('phone') or None,
            address=data.get('address') or None,
            profile_photo_url=data.get('profile_photo_url') or None,
            employment_relationship=data.get('employment_relationship', 'dependencia'),
            emergency_contact_name=data.get('emergency_contact_name') or None,
            emergency_contact_phone=data.get('emergency_contact_phone') or None,
            emergency_contact_relationship=data.get('emergency_contact_relationship') or None,
            hire_date=hire_date,
            status='activo',
            current_job_position_id=data['job_position_id'],
            created_by_id=current_user.id
        )
        
        validation_errors = employee.validate()
        if validation_errors:
            db.session.rollback()
            return jsonify({'error': ', '.join(validation_errors)}), 400
        
        db.session.add(employee)
        db.session.flush()
        
        job_history = EmployeeJobHistory(
            employee_id=employee.id,
            job_position_id=data['job_position_id'],
            start_date=hire_date,
            notes=data.get('notes', 'Ingreso inicial'),
            created_by_id=current_user.id
        )
        db.session.add(job_history)
        
        db.session.commit()
        print(f"[CREATE EMPLOYEE] Empleado creado exitosamente: {employee.id}")
        
        return jsonify(employee.to_dict(include_sensitive=True)), 201
        
    except Exception as e:
        print(f"[CREATE EMPLOYEE ERROR] Error al crear empleado: {str(e)}")
        print(f"[CREATE EMPLOYEE ERROR] Tipo de error: {type(e).__name__}")
        import traceback
        print(f"[CREATE EMPLOYEE ERROR] Traceback: {traceback.format_exc()}")
        db.session.rollback()
        return jsonify({'error': f'Error al crear empleado: {str(e)}'}), 500

@bp.route('/me', methods=['GET'])
@token_required
@authenticated_only
def get_my_profile(current_user):
    if not current_user.employee:
        return jsonify({'error': 'No se encontró perfil de empleado'}), 404
    
    employee = current_user.employee
    return jsonify(employee.to_dict(include_sensitive=True, include_history=True)), 200

@bp.route('/me', methods=['PUT'])
@token_required
@authenticated_only
def update_my_profile(current_user):
    if not current_user.employee:
        return jsonify({'error': 'No se encontró perfil de empleado'}), 404
    
    employee = current_user.employee
    data = request.get_json()
    
    print(f"[UPDATE PROFILE] Usuario: {current_user.email}, Datos recibidos: {data}")
    
    allowed_fields = ['phone', 'address', 'emergency_contact_name', 
                     'emergency_contact_phone', 'emergency_contact_relationship',
                     'profile_photo_url', 'cuil', 'birth_date', 'email']
    
    for key in data.keys():
        if key not in allowed_fields:
            print(f"[UPDATE PROFILE ERROR] Campo no autorizado: {key}")
            return jsonify({'error': f'No autorizado para modificar el campo: {key}'}), 403
    
    if 'email' in data:
        data['email'] = _normalize_email(data['email'])
        if not data['email']:
            return jsonify({'error': 'El email es requerido'}), 400
    if 'email' in data and data['email'] != employee.user.email:
        if User.query.filter_by(email=data['email']).first():
            print(f"[UPDATE PROFILE ERROR] Email ya registrado: {data['email']}")
            return jsonify({'error': 'El email ya está registrado'}), 400
        employee.user.email = data['email']
    
    if 'phone' in data:
        employee.phone = data['phone']
    if 'address' in data:
        employee.address = data['address']
    if 'profile_photo_url' in data:
        employee.profile_photo_url = data['profile_photo_url']
    if 'emergency_contact_name' in data:
        employee.emergency_contact_name = data['emergency_contact_name']
    if 'emergency_contact_phone' in data:
        employee.emergency_contact_phone = data['emergency_contact_phone']
    if 'emergency_contact_relationship' in data:
        employee.emergency_contact_relationship = data['emergency_contact_relationship']
    
    if 'cuil' in data:
        if data['cuil'] and Employee.query.filter(Employee.cuil == data['cuil'], Employee.id != employee.id).first():
            print(f"[UPDATE PROFILE ERROR] CUIL ya registrado: {data['cuil']}")
            return jsonify({'error': 'El CUIL ya está registrado'}), 400
        employee.cuil = data['cuil'] if data['cuil'] else None
    
    if 'birth_date' in data and data['birth_date']:
        try:
            birth_date = datetime.strptime(data['birth_date'], '%Y-%m-%d').date()
            age = date.today().year - birth_date.year - ((date.today().month, date.today().day) < (birth_date.month, birth_date.day))
            if age < 18:
                print(f"[UPDATE PROFILE ERROR] Edad menor a 18: {age}")
                return jsonify({'error': 'Debe tener al menos 18 años'}), 400
            employee.birth_date = birth_date
        except ValueError as e:
            print(f"[UPDATE PROFILE ERROR] Formato de fecha inválido: {str(e)}")
            return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    employee.updated_by_id = current_user.id
    employee.updated_at = datetime.utcnow()
    
    try:
        db.session.commit()
        print(f"[UPDATE PROFILE] Perfil actualizado exitosamente para {current_user.email}")
    except Exception as e:
        db.session.rollback()
        print(f"[UPDATE PROFILE ERROR] Error en commit: {str(e)}")
        return jsonify({'error': f'Error al actualizar perfil: {str(e)}'}), 500
    
    return jsonify(employee.to_dict(include_sensitive=True, include_history=True)), 200

@bp.route('/<int:employee_id>', methods=['PUT'])
@token_required
@authenticated_only
def update_employee(current_user, employee_id):
    employee = Employee.query.get_or_404(employee_id)
    
    is_admin = current_user.role == 'admin'
    is_own_profile = current_user.employee and current_user.employee.id == employee_id
    
    if not is_admin and not is_own_profile:
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    
    if is_own_profile and not is_admin:
        allowed_fields = ['phone', 'address', 'emergency_contact_name', 
                         'emergency_contact_phone', 'emergency_contact_relationship',
                         'profile_photo_url', 'cuil', 'birth_date', 'email']
        for key in data.keys():
            if key not in allowed_fields:
                return jsonify({'error': f'No autorizado para modificar el campo: {key}'}), 403
    
    if 'email' in data:
        data['email'] = _normalize_email(data['email'])
        if not data['email']:
            return jsonify({'error': 'El email es requerido'}), 400
    if 'email' in data and data['email'] != employee.user.email:
        if User.query.filter_by(email=data['email']).first():
            return jsonify({'error': 'El email ya está registrado'}), 400
        employee.user.email = data['email']
    
    if 'first_name' in data:
        employee.first_name = data['first_name']
    if 'last_name' in data:
        employee.last_name = data['last_name']
    if 'phone' in data:
        employee.phone = data['phone']
    if 'address' in data:
        employee.address = data['address']
    if 'profile_photo_url' in data:
        employee.profile_photo_url = data['profile_photo_url']
    if 'emergency_contact_name' in data:
        employee.emergency_contact_name = data['emergency_contact_name']
    if 'emergency_contact_phone' in data:
        employee.emergency_contact_phone = data['emergency_contact_phone']
    if 'emergency_contact_relationship' in data:
        employee.emergency_contact_relationship = data['emergency_contact_relationship']
    
    if 'birth_date' in data:
        try:
            birth_date = datetime.strptime(data['birth_date'], '%Y-%m-%d').date()
            age = date.today().year - birth_date.year - ((date.today().month, date.today().day) < (birth_date.month, birth_date.day))
            if age < 18:
                return jsonify({'error': 'Debe tener al menos 18 años'}), 400
            employee.birth_date = birth_date
        except ValueError:
            return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    if is_admin:
        if 'dni' in data and data['dni'] != employee.dni:
            if Employee.query.filter(Employee.dni == data['dni'], Employee.id != employee_id).first():
                return jsonify({'error': 'El DNI ya está registrado'}), 400
            employee.dni = data['dni']
        
        if 'cuil' in data and data['cuil'] != employee.cuil:
            if data['cuil'] and Employee.query.filter(Employee.cuil == data['cuil'], Employee.id != employee_id).first():
                return jsonify({'error': 'El CUIL ya está registrado'}), 400
            employee.cuil = data['cuil'] or None
        
        if 'employment_relationship' in data:
            employee.employment_relationship = data['employment_relationship']
        if 'status' in data:
            old_status = employee.status
            employee.status = data['status']
            
            if old_status != 'inactivo' and data['status'] == 'inactivo':
                Shift.query.filter(
                    Shift.employee_id == employee_id,
                    Shift.shift_date >= date.today()
                ).delete()
                employee.user.is_active = False
        
        if 'job_position_id' in data and data['job_position_id'] != employee.current_job_position_id:
            current_history = EmployeeJobHistory.query.filter_by(
                employee_id=employee_id,
                end_date=None
            ).first()
            
            if current_history:
                current_history.end_date = date.today()
            
            new_history = EmployeeJobHistory(
                employee_id=employee_id,
                job_position_id=data['job_position_id'],
                start_date=date.today(),
                notes=data.get('job_change_notes', 'Cambio de puesto'),
                created_by_id=current_user.id
            )
            db.session.add(new_history)
            employee.current_job_position_id = data['job_position_id']
    
    employee.updated_by_id = current_user.id
    employee.updated_at = datetime.utcnow()
    
    validation_errors = employee.validate()
    if validation_errors:
        db.session.rollback()
        return jsonify({'error': ', '.join(validation_errors)}), 400
    
    db.session.commit()
    
    return jsonify(employee.to_dict(include_sensitive=True, include_history=True)), 200

@bp.route('/<int:employee_id>/deactivate', methods=['PATCH'])
@token_required
@module_required('Employees')
def deactivate_employee(current_user, employee_id):
    employee = Employee.query.get_or_404(employee_id)
    
    if employee.status == 'inactivo':
        return jsonify({'error': 'El empleado ya está inactivo'}), 400
    
    employee.status = 'inactivo'
    employee.user.is_active = False
    employee.updated_by_id = current_user.id
    employee.updated_at = datetime.utcnow()
    
    Shift.query.filter(
        Shift.employee_id == employee_id,
        Shift.shift_date >= date.today()
    ).delete()
    
    db.session.commit()
    
    return jsonify({
        'message': 'Empleado desactivado exitosamente',
        'employee': employee.to_dict()
    }), 200

@bp.route('/<int:employee_id>/reset-password', methods=['POST'])
@token_required
@admin_required
def reset_employee_password(current_user, employee_id):
    """El admin le asigna una contraseña nueva a un empleado que no puede ingresar."""
    employee = Employee.query.get_or_404(employee_id)
    new_password = (request.get_json() or {}).get('new_password') or ''
    if len(new_password) < 6:
        return jsonify({'error': 'La contraseña debe tener al menos 6 caracteres'}), 400

    employee.user.set_password(new_password)
    employee.updated_by_id = current_user.id
    employee.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': 'Contraseña actualizada', 'email': employee.user.email}), 200

@bp.route('/<int:employee_id>/change-status', methods=['PATCH'])
@token_required
@module_required('Employees')
def change_employee_status(current_user, employee_id):
    employee = Employee.query.get_or_404(employee_id)
    data = request.get_json()
    
    if 'status' not in data:
        return jsonify({'error': 'Campo status requerido'}), 400
    
    valid_statuses = ['activo', 'inactivo', 'suspendido', 'vacaciones', 'licencia']
    if data['status'] not in valid_statuses:
        return jsonify({'error': 'Estado inválido'}), 400
    
    old_status = employee.status
    employee.status = data['status']
    
    if old_status != 'inactivo' and data['status'] == 'inactivo':
        Shift.query.filter(
            Shift.employee_id == employee_id,
            Shift.shift_date >= date.today()
        ).delete()
        employee.user.is_active = False
    elif old_status == 'inactivo' and data['status'] != 'inactivo':
        employee.user.is_active = True
    
    employee.updated_by_id = current_user.id
    employee.updated_at = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({
        'message': f'Estado cambiado de {old_status} a {data["status"]}',
        'employee': employee.to_dict()
    }), 200

@bp.route('/<int:employee_id>/job-history', methods=['GET'])
@token_required
@authenticated_only
def get_employee_job_history(current_user, employee_id):
    if current_user.role != 'admin':
        employee = Employee.query.filter_by(user_id=current_user.id).first()
        if not employee or employee.id != employee_id:
            return jsonify({'error': 'No autorizado'}), 403
    
    history = EmployeeJobHistory.query.filter_by(employee_id=employee_id).order_by(
        EmployeeJobHistory.start_date.desc()
    ).all()
    
    return jsonify([h.to_dict() for h in history]), 200
