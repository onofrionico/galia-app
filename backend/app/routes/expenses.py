from flask import Blueprint, request, jsonify, Response
from app.extensions import db
from app.models.expense import Expense, ExpenseCategory
from app.models.supplier import Supplier
from app.utils.decorators import module_required, authenticated_only
from app.utils.jwt_utils import token_required
from datetime import datetime
from sqlalchemy import func
from sqlalchemy.orm import joinedload
import csv
import io
import logging

logger = logging.getLogger(__name__)

bp = Blueprint('expenses', __name__, url_prefix='/api/v1/expenses')

@bp.route('', methods=['GET'])
@token_required
@module_required('Expenses')
def get_expenses(current_user):
    """Get expenses with optional filtering and pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = max(1, min(request.args.get('per_page', 50, type=int) or 50, 200))
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    proveedor = request.args.get('proveedor')
    category_id = request.args.get('category_id', type=int)
    estado_pago = request.args.get('estado_pago')
    medio_pago = request.args.get('medio_pago')
    
    query = Expense.query.options(joinedload(Expense.supplier))
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            query = query.filter(Expense.fecha >= fecha_desde_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_desde inválido. Use YYYY-MM-DD'}), 400
    
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            query = query.filter(Expense.fecha <= fecha_hasta_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_hasta inválido. Use YYYY-MM-DD'}), 400
    
    if proveedor:
        query = query.filter(Expense.proveedor.ilike(f'%{proveedor}%'))
    
    if category_id:
        query = query.filter(Expense.category_id == category_id)
    
    if estado_pago:
        query = query.filter(Expense.estado_pago == estado_pago)
    
    if medio_pago:
        query = query.filter(Expense.medio_pago == medio_pago)
    
    total = query.count()
    expenses = query.order_by(Expense.fecha.desc(), Expense.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'expenses': [expense.to_dict() for expense in expenses.items],
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': expenses.pages
    }), 200


@bp.route('/stats', methods=['GET'])
@token_required
@module_required('Expenses')
def get_expense_stats(current_user):
    """Get expense statistics"""
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    
    query = Expense.query.filter(Expense.cancelado == False)
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            query = query.filter(Expense.fecha >= fecha_desde_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_desde inválido. Use YYYY-MM-DD'}), 400
    
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            query = query.filter(Expense.fecha <= fecha_hasta_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_hasta inválido. Use YYYY-MM-DD'}), 400
    
    total_gastos = query.count()
    total_importe = query.with_entities(func.sum(Expense.importe)).scalar() or 0
    
    por_categoria = db.session.query(
        ExpenseCategory.id,
        ExpenseCategory.name,
        ExpenseCategory.expense_type,
        func.count(Expense.id).label('cantidad'),
        func.sum(Expense.importe).label('total')
    ).join(Expense, Expense.category_id == ExpenseCategory.id).filter(Expense.cancelado == False)
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            por_categoria = por_categoria.filter(Expense.fecha >= fecha_desde_dt)
        except ValueError:
            pass
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            por_categoria = por_categoria.filter(Expense.fecha <= fecha_hasta_dt)
        except ValueError:
            pass
    
    por_categoria = por_categoria.group_by(ExpenseCategory.id, ExpenseCategory.name, ExpenseCategory.expense_type).all()
    
    por_medio_pago = db.session.query(
        Expense.medio_pago,
        func.count(Expense.id).label('cantidad'),
        func.sum(Expense.importe).label('total')
    ).filter(Expense.cancelado == False)
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            por_medio_pago = por_medio_pago.filter(Expense.fecha >= fecha_desde_dt)
        except ValueError:
            pass
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            por_medio_pago = por_medio_pago.filter(Expense.fecha <= fecha_hasta_dt)
        except ValueError:
            pass
    
    por_medio_pago = por_medio_pago.group_by(Expense.medio_pago).all()
    
    por_proveedor = db.session.query(
        Expense.proveedor,
        func.count(Expense.id).label('cantidad'),
        func.sum(Expense.importe).label('total')
    ).filter(Expense.cancelado == False)
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            por_proveedor = por_proveedor.filter(Expense.fecha >= fecha_desde_dt)
        except ValueError:
            pass
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            por_proveedor = por_proveedor.filter(Expense.fecha <= fecha_hasta_dt)
        except ValueError:
            pass
    
    por_proveedor = por_proveedor.group_by(Expense.proveedor).order_by(func.sum(Expense.importe).desc()).limit(10).all()
    
    return jsonify({
        'total_gastos': total_gastos,
        'total_importe': float(total_importe),
        'por_categoria': [{'id': cat_id, 'categoria': cat_name, 'expense_type': exp_type, 'cantidad': cant, 'total': float(tot or 0)} for cat_id, cat_name, exp_type, cant, tot in por_categoria],
        'por_medio_pago': [{'medio_pago': m or 'Sin especificar', 'cantidad': cant, 'total': float(tot or 0)} for m, cant, tot in por_medio_pago],
        'top_proveedores': [{'proveedor': p or 'Sin proveedor', 'cantidad': cant, 'total': float(tot or 0)} for p, cant, tot in por_proveedor]
    }), 200


@bp.route('', methods=['POST'])
@token_required
@module_required('Expenses')
def create_expense(current_user):
    """Create a new expense"""
    data = request.get_json()
    
    if not data.get('fecha'):
        return jsonify({'error': 'La fecha es requerida'}), 400
    
    if not data.get('importe'):
        return jsonify({'error': 'El importe es requerido'}), 400
    
    try:
        fecha = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido. Use YYYY-MM-DD'}), 400
    
    fecha_vencimiento = None
    if data.get('fecha_vencimiento'):
        try:
            fecha_vencimiento = datetime.strptime(data['fecha_vencimiento'], '%Y-%m-%d').date()
        except ValueError:
            pass
    
    # Validate category_id if provided
    category_id = data.get('category_id')
    if category_id:
        category = ExpenseCategory.query.get(category_id)
        if not category or not category.is_active:
            return jsonify({'error': 'Categoría inválida o inactiva'}), 400
    else:
        return jsonify({'error': 'La categoría es requerida'}), 400
    
    supplier_id = data.get('supplier_id')
    if supplier_id is not None and (isinstance(supplier_id, bool) or not isinstance(supplier_id, int)):
        return jsonify({'error': 'supplier_id debe ser un entero'}), 400
    if supplier_id:
        supplier = Supplier.query.get(supplier_id)
        if not supplier or not supplier.is_active:
            return jsonify({'error': 'Proveedor inválido o inactivo'}), 400

    expense = Expense(
        fecha=fecha,
        fecha_vencimiento=fecha_vencimiento,
        proveedor=data.get('proveedor'),
        category_id=category_id,
        supplier_id=supplier_id,
        comentario=data.get('comentario'),
        estado_pago=data.get('estado_pago', 'Pendiente'),
        importe=data.get('importe', 0),
        de_caja=data.get('de_caja', False),
        caja=data.get('caja'),
        medio_pago=data.get('medio_pago'),
        numero_fiscal=data.get('numero_fiscal'),
        tipo_comprobante=data.get('tipo_comprobante'),
        numero_comprobante=data.get('numero_comprobante'),
        creado_por=data.get('creado_por', current_user.username if hasattr(current_user, 'username') else 'Sistema'),
        cancelado=data.get('cancelado', False)
    )
    
    db.session.add(expense)
    db.session.commit()
    
    return jsonify(expense.to_dict()), 201


@bp.route('/<int:expense_id>', methods=['GET'])
@token_required
@module_required('Expenses')
def get_expense(current_user, expense_id):
    """Get a single expense by ID"""
    expense = Expense.query.get_or_404(expense_id)
    return jsonify(expense.to_dict()), 200


@bp.route('/<int:expense_id>', methods=['PUT'])
@token_required
@module_required('Expenses')
def update_expense(current_user, expense_id):
    """Update an expense"""
    expense = Expense.query.get_or_404(expense_id)
    data = request.get_json()
    
    if data.get('fecha'):
        try:
            expense.fecha = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    if data.get('fecha_vencimiento'):
        try:
            expense.fecha_vencimiento = datetime.strptime(data['fecha_vencimiento'], '%Y-%m-%d').date()
        except ValueError:
            pass
    elif 'fecha_vencimiento' in data and not data['fecha_vencimiento']:
        expense.fecha_vencimiento = None
    
    # Handle category_id update separately with validation
    if 'category_id' in data:
        category_id = data['category_id']
        if category_id:
            try:
                category_id = int(category_id)
            except (TypeError, ValueError):
                return jsonify({'error': 'Categoría inválida o inactiva'}), 400
            if category_id != expense.category_id:
                category = ExpenseCategory.query.get(category_id)
                if not category or not category.is_active:
                    return jsonify({'error': 'Categoría inválida o inactiva'}), 400
                if expense.source == 'fudo':
                    expense.category_overridden = True
                expense.category_id = category_id
        else:
            return jsonify({'error': 'La categoría es requerida'}), 400
    
    if 'supplier_id' in data:
        new_supplier_id = data['supplier_id']
        if new_supplier_id is not None and (isinstance(new_supplier_id, bool) or not isinstance(new_supplier_id, int)):
            return jsonify({'error': 'supplier_id debe ser un entero'}), 400
        if new_supplier_id != expense.supplier_id:
            if new_supplier_id is not None:
                supplier = Supplier.query.get(new_supplier_id)
                if not supplier or not supplier.is_active:
                    return jsonify({'error': 'Proveedor inválido o inactivo'}), 400
            if expense.source == 'fudo':
                expense.supplier_overridden = True
            expense.supplier_id = new_supplier_id

    updatable_fields = ['proveedor', 'comentario',
                        'estado_pago', 'importe', 'de_caja', 'caja', 'medio_pago',
                        'numero_fiscal', 'tipo_comprobante', 'numero_comprobante',
                        'creado_por', 'cancelado']
    
    for field in updatable_fields:
        if field in data:
            setattr(expense, field, data[field])
    
    db.session.commit()
    return jsonify(expense.to_dict()), 200


@bp.route('/<int:expense_id>', methods=['DELETE'])
@token_required
@module_required('Expenses')
def delete_expense(current_user, expense_id):
    """Anula un gasto (borrado lógico: queda en la base con cancelado=True)."""
    from app.models.pos.cash import CashMovement
    expense = Expense.query.get_or_404(expense_id)
    if CashMovement.query.filter_by(expense_id=expense.id).first():
        return jsonify({'error': 'El gasto está ligado a un movimiento de caja; anulalo desde la caja'}), 409
    if not expense.cancelado:
        expense.cancelado = True
        logger.info(f"[AUDIT] gasto {expense.id} anulado por user {current_user.id} (importe {expense.importe})")
        db.session.commit()
    return jsonify({'message': 'Gasto anulado correctamente'}), 200


@bp.route('/import', methods=['POST'])
@token_required
@module_required('Expenses')
def import_expenses(current_user):
    """Import expenses from CSV file"""
    if 'file' not in request.files:
        return jsonify({'error': 'No se envió ningún archivo'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No se seleccionó ningún archivo'}), 400
    
    if not file.filename.endswith('.csv'):
        return jsonify({'error': 'El archivo debe ser un CSV'}), 400
    
    try:
        stream = io.StringIO(file.stream.read().decode('utf-8-sig'))
        reader = csv.DictReader(stream)
        
        results = {
            'total_rows': 0,
            'imported': 0,
            'updated': 0,
            'skipped': 0,
            'errors': []
        }
        
        for row_num, row in enumerate(reader, start=2):
            results['total_rows'] += 1
            
            try:
                external_id = row.get('Id', '').strip()
                
                if external_id:
                    existing = Expense.query.filter_by(external_id=int(external_id)).first()
                    if existing:
                        results['skipped'] += 1
                        continue
                
                expense = Expense.from_csv_row(row)
                
                if not expense.fecha:
                    results['errors'].append({
                        'row': row_num,
                        'data': dict(row),
                        'errors': ['La fecha es requerida o tiene formato inválido']
                    })
                    continue
                
                db.session.add(expense)
                results['imported'] += 1
                
            except Exception as e:
                results['errors'].append({
                    'row': row_num,
                    'data': dict(row),
                    'errors': [str(e)]
                })
        
        db.session.commit()
        
        return jsonify({
            'message': f"Importación completada: {results['imported']} registros importados",
            'results': results
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Error procesando el archivo: {str(e)}'}), 500


@bp.route('/export', methods=['GET'])
@token_required
@module_required('Expenses')
def export_expenses(current_user):
    """Export expenses to CSV"""
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    
    query = Expense.query
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            query = query.filter(Expense.fecha >= fecha_desde_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_desde inválido. Use YYYY-MM-DD'}), 400
    
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            query = query.filter(Expense.fecha <= fecha_hasta_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_hasta inválido. Use YYYY-MM-DD'}), 400
    
    expenses = query.order_by(Expense.fecha.desc(), Expense.id.desc()).all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow([
        'Id', 'Fecha', 'Fecha de vencimiento', 'Proveedor', 'Categoría', 
        'Tipo de Gasto', 'Comentario', 'Estado del pago', 'Importe', 'De Caja',
        'Caja', 'Medio de pago', 'Número Fiscal', 'Tipo de comprobante',
        'N° de comprobante', 'Creado por', 'Cancelado'
    ])
    
    for expense in expenses:
        writer.writerow([
            expense.external_id or expense.id,
            expense.fecha.strftime('%d/%m/%Y') if expense.fecha else '',
            expense.fecha_vencimiento.strftime('%d/%m/%Y') if expense.fecha_vencimiento else '',
            expense.proveedor or '',
            expense.category_rel.name if expense.category_rel else 'Sin categoría',
            expense.category_rel.expense_type if expense.category_rel else '',
            expense.comentario or '',
            expense.estado_pago or '',
            expense.importe or 0,
            'Sí' if expense.de_caja else 'No',
            expense.caja or '',
            expense.medio_pago or '',
            expense.numero_fiscal or '',
            expense.tipo_comprobante or '',
            expense.numero_comprobante or '',
            expense.creado_por or '',
            'Sí' if expense.cancelado else 'No'
        ])
    
    output.seek(0)
    
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=gastos_export.csv'}
    )


@bp.route('/filters', methods=['GET'])
@token_required
@module_required('Expenses')
def get_filter_options(current_user):
    """Get available filter options"""
    # Get categories from ExpenseCategory table
    categorias = ExpenseCategory.query.filter_by(is_active=True).all()
    proveedores = db.session.query(Expense.proveedor).distinct().all()
    estados_pago = db.session.query(Expense.estado_pago).distinct().all()
    medios_pago = db.session.query(Expense.medio_pago).distinct().all()
    
    return jsonify({
        'categorias': [{'id': c.id, 'name': c.name, 'expense_type': c.expense_type} for c in categorias],
        'proveedores': [p[0] for p in proveedores if p[0]],
        'estados_pago': [e[0] for e in estados_pago if e[0]],
        'medios_pago': [m[0] for m in medios_pago if m[0]]
    }), 200


@bp.route('/categories', methods=['GET'])
@token_required
@authenticated_only
def get_categories(current_user):
    categories = ExpenseCategory.query.filter_by(is_active=True).all()
    return jsonify([category.to_dict() for category in categories]), 200


@bp.route('/unclassified', methods=['GET'])
@token_required
@module_required('Expenses')
def get_unclassified_expenses(current_user):
    """Get expenses for classification (unclassified or all)"""
    page = request.args.get('page', 1, type=int)
    per_page = max(1, min(request.args.get('per_page', 100, type=int) or 100, 200))
    only_unclassified = request.args.get('only_unclassified', 'true').lower() == 'true'
    
    query = Expense.query.filter(Expense.cancelado == False)
    
    if only_unclassified:
        query = query.filter(Expense.category_id.is_(None))
    
    total = query.count()
    expenses = query.order_by(Expense.fecha.desc(), Expense.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'expenses': [expense.to_dict() for expense in expenses.items],
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': expenses.pages
    }), 200


@bp.route('/classify', methods=['POST'])
@token_required
@module_required('Expenses')
def classify_expenses(current_user):
    """Classify multiple expenses at once"""
    data = request.get_json()
    
    if not data.get('classifications'):
        return jsonify({'error': 'Se requiere el campo classifications'}), 400
    
    classifications = data['classifications']
    updated_count = 0
    errors = []
    
    for classification in classifications:
        expense_id = classification.get('expense_id')
        category_id = classification.get('category_id')
        
        if not expense_id or not category_id:
            continue
        
        try:
            expense = Expense.query.get(expense_id)
            if expense:
                category = ExpenseCategory.query.get(category_id)
                if category and category.is_active:
                    if category_id != expense.category_id and expense.source == 'fudo':
                        expense.category_overridden = True
                    expense.category_id = category_id
                    updated_count += 1
                else:
                    errors.append(f'Categoría {category_id} no encontrada o inactiva')
            else:
                errors.append(f'Gasto {expense_id} no encontrado')
        except Exception as e:
            errors.append(f'Error al clasificar gasto {expense_id}: {str(e)}')
    
    try:
        db.session.commit()
        return jsonify({
            'message': f'{updated_count} gastos clasificados correctamente',
            'updated_count': updated_count,
            'errors': errors
        }), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Error al guardar clasificaciones: {str(e)}'}), 500
