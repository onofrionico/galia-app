import calendar
from flask import Blueprint, request, jsonify
from datetime import datetime, date, timedelta
from decimal import Decimal
from sqlalchemy import func, and_, or_, extract, text
from app.utils.decorators import module_required
from app.utils.jwt_utils import token_required
from app.extensions import db
from app.models.sale import Sale
from app.models.sale_item import SaleItem
from app.models.expense import Expense, ExpenseCategory
from app.models.payroll import Payroll
from app.models.shift import Shift
from app.models.report_goal import ReportGoal, DashboardSnapshot

bp = Blueprint('reports', __name__, url_prefix='/api/v1/reports')


def parse_date(date_str):
    """Parse date string to date object"""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return None


def get_period_dates(period_type, reference_date=None):
    """Get start and end dates for a given period type"""
    if reference_date is None:
        reference_date = date.today()
    
    if period_type == 'diario':
        return reference_date, reference_date
    elif period_type == 'semanal':
        start = reference_date - timedelta(days=reference_date.weekday())
        end = start + timedelta(days=6)
        return start, end
    elif period_type == 'mensual':
        start = reference_date.replace(day=1)
        next_month = start.replace(day=28) + timedelta(days=4)
        end = next_month - timedelta(days=next_month.day)
        return start, end
    elif period_type == 'trimestral':
        quarter = (reference_date.month - 1) // 3
        start = date(reference_date.year, quarter * 3 + 1, 1)
        if quarter == 3:
            end = date(reference_date.year, 12, 31)
        else:
            end = date(reference_date.year, (quarter + 1) * 3 + 1, 1) - timedelta(days=1)
        return start, end
    elif period_type == 'anual':
        start = date(reference_date.year, 1, 1)
        end = date(reference_date.year, 12, 31)
        return start, end
    else:
        return reference_date, reference_date


# ==================== DASHBOARD ====================

@bp.route('/dashboard', methods=['GET'])
@token_required
@module_required('Reports')
def get_dashboard(current_user):
    """Obtener métricas principales del dashboard
    
    Query params:
    - period: diario, semanal, mensual, trimestral, anual (usado si no se especifican fechas)
    - date: fecha de referencia para el período (YYYY-MM-DD)
    - start_date: fecha inicio del rango (YYYY-MM-DD) - tiene prioridad sobre period
    - end_date: fecha fin del rango (YYYY-MM-DD) - tiene prioridad sobre period
    """
    period_type = request.args.get('period', 'mensual')
    date_str = request.args.get('date')
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    # Prioridad: rango de fechas explícito > período relativo
    if start_date_str and end_date_str:
        start_date = parse_date(start_date_str)
        end_date = parse_date(end_date_str)
        if not start_date or not end_date:
            return jsonify({'error': 'Formato de fecha inválido. Use YYYY-MM-DD'}), 400
        if start_date > end_date:
            start_date, end_date = end_date, start_date
        period_type = 'custom'
    else:
        reference_date = parse_date(date_str) if date_str else date.today()
        start_date, end_date = get_period_dates(period_type, reference_date)
    
    # Calcular período anterior para comparación
    period_length = (end_date - start_date).days + 1
    prev_end_date = start_date - timedelta(days=1)
    prev_start_date = prev_end_date - timedelta(days=period_length - 1)
    
    # Métricas de ventas
    sales_data = get_sales_metrics(start_date, end_date)
    prev_sales_data = get_sales_metrics(prev_start_date, prev_end_date)
    
    # Métricas de gastos
    expenses_data = get_expenses_metrics(start_date, end_date)
    prev_expenses_data = get_expenses_metrics(prev_start_date, prev_end_date)
    
    # Métricas de sueldos/payroll
    payroll_data = get_payroll_metrics(start_date, end_date)
    prev_payroll_data = get_payroll_metrics(prev_start_date, prev_end_date)
    
    # Calcular rentabilidad
    total_ingresos = sales_data['total']
    total_gastos = expenses_data['total']
    total_sueldos = payroll_data['total']
    resultado_neto = total_ingresos - total_gastos - total_sueldos

    # Calcular GAO (Grado de Apalancamiento Operativo)
    apalancamiento = calculate_gao(
        ventas=total_ingresos,
        costos_variables=expenses_data['directos'],
        resultado_operativo=resultado_neto
    )

    rentabilidad = (resultado_neto / total_ingresos * 100) if total_ingresos > 0 else 0
    
    # Calcular variaciones
    def calc_variation(current, previous):
        if previous == 0:
            return 100 if current > 0 else 0
        return round(((current - previous) / previous) * 100, 1)
    
    # Obtener metas activas
    goals = get_goals_progress(sales_data, expenses_data, payroll_data, total_ingresos)
    
    return jsonify({
        'period': {
            'type': period_type,
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'ventas': {
            'total': sales_data['total'],
            'cantidad': sales_data['count'],
            'ticket_promedio': sales_data['ticket_promedio'],
            'variacion': calc_variation(sales_data['total'], prev_sales_data['total'])
        },
        'gastos': {
            'total': expenses_data['total'],
            'directos': expenses_data['directos'],
            'indirectos': expenses_data['indirectos'],
            'variacion': calc_variation(expenses_data['total'], prev_expenses_data['total'])
        },
        'sueldos': {
            'total': payroll_data['total'],
            'horas_trabajadas': payroll_data['horas'],
            'variacion': calc_variation(payroll_data['total'], prev_payroll_data['total'])
        },
        'rentabilidad': {
            'resultado_neto': resultado_neto,
            'margen_porcentaje': round(rentabilidad, 1),
            'margen_bruto': total_ingresos - expenses_data['directos'],
            'margen_bruto_porcentaje': round((total_ingresos - expenses_data['directos']) / total_ingresos * 100, 1) if total_ingresos > 0 else 0
        },
        'punto_equilibrio': calculate_break_even_point(
            total_ingresos,
            expenses_data['directos'],
            expenses_data['indirectos'],
            payroll_data['total']
        ),
        'goals': goals,
        'apalancamiento': apalancamiento
    }), 200


def get_sales_metrics(start_date, end_date):
    """Calcular métricas de ventas para un período"""
    result = db.session.query(
        func.coalesce(func.sum(Sale.total), 0).label('total'),
        func.count(Sale.id).label('count')
    ).filter(
        Sale.fecha >= start_date,
        Sale.fecha <= end_date,
        Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None)
    ).first()
    
    total = float(result.total) if result.total else 0
    count = result.count or 0
    
    return {
        'total': total,
        'count': count,
        'ticket_promedio': round(total / count, 2) if count > 0 else 0
    }


def get_expenses_metrics(start_date, end_date):
    """Calcular métricas de gastos para un período"""
    # Total de gastos
    total_result = db.session.query(
        func.coalesce(func.sum(Expense.importe), 0)
    ).filter(
        Expense.fecha >= start_date,
        Expense.fecha <= end_date,
        Expense.cancelado == False
    ).scalar()
    
    total = float(total_result) if total_result else 0
    
    # Gastos por tipo (directo/indirecto) - basado en expense_type de la categoría
    from app.models.expense import ExpenseCategory
    
    directos_result = db.session.query(
        func.coalesce(func.sum(Expense.importe), 0)
    ).outerjoin(ExpenseCategory, Expense.category_id == ExpenseCategory.id).filter(
        Expense.fecha >= start_date,
        Expense.fecha <= end_date,
        Expense.cancelado == False,
        ExpenseCategory.expense_type == 'directo'
    ).scalar()
    
    # Indirectos incluye gastos con expense_type='indirecto' O sin categoría (NULL)
    indirectos_result = db.session.query(
        func.coalesce(func.sum(Expense.importe), 0)
    ).outerjoin(ExpenseCategory, Expense.category_id == ExpenseCategory.id).filter(
        Expense.fecha >= start_date,
        Expense.fecha <= end_date,
        Expense.cancelado == False,
        or_(ExpenseCategory.expense_type == 'indirecto', Expense.category_id.is_(None))
    ).scalar()
    
    directos = float(directos_result) if directos_result else 0
    indirectos = float(indirectos_result) if indirectos_result else 0
    
    return {
        'total': total,
        'directos': directos,
        'indirectos': indirectos
    }


def _payroll_accrual_period(payroll):
    """Días que cubre una nómina: su mes, o el semestre para el SAC (13 = ene–jun, 14 = jul–dic)."""
    if payroll.month == 13:
        return date(payroll.year, 1, 1), date(payroll.year, 6, 30)
    if payroll.month == 14:
        return date(payroll.year, 7, 1), date(payroll.year, 12, 31)
    last_day = calendar.monthrange(payroll.year, payroll.month)[1]
    return date(payroll.year, payroll.month, 1), date(payroll.year, payroll.month, last_day)


def get_payroll_metrics(start_date, end_date):
    """Calcular métricas de sueldos/payroll para un período.

    Cada nómina se reparte en partes iguales entre los días que cubre (su mes, o el
    semestre para el SAC) y se suma la parte que cae dentro del rango, así un día o una
    semana no cargan el sueldo del mes entero.
    """
    payrolls = Payroll.query.filter(Payroll.year >= start_date.year, Payroll.year <= end_date.year).all()

    total = 0.0
    horas = 0.0
    for p in payrolls:
        period_start, period_end = _payroll_accrual_period(p)
        overlap = (min(end_date, period_end) - max(start_date, period_start)).days + 1
        if overlap <= 0:
            continue
        share = overlap / ((period_end - period_start).days + 1)
        # gross_salary + extraordinary_amount cubre tanto sueldos normales como aguinaldos
        total += (float(p.gross_salary) + float(p.extraordinary_amount or 0)) * share
        horas += float(p.hours_worked) * share

    return {
        'total': total,
        'horas': horas
    }


def calculate_break_even_point(ventas, costos_directos, costos_indirectos, sueldos):
    """
    Calcula el punto de equilibrio.
    
    Punto de Equilibrio = Costos Fijos / Margen de Contribución
    
    Donde:
    - Costos Fijos = Gastos Indirectos + Sueldos
    - Costos Variables = Gastos Directos (mercadería, insumos)
    - Margen de Contribución = 1 - (Costos Variables / Ventas)
    
    Returns:
        dict con punto de equilibrio en pesos y porcentaje de cobertura actual
    """
    costos_fijos = costos_indirectos + sueldos
    costos_variables = costos_directos
    
    # Si no hay ventas, no podemos calcular el margen de contribución
    if ventas <= 0:
        return {
            'punto_equilibrio_pesos': 0,
            'costos_fijos': costos_fijos,
            'costos_variables': costos_variables,
            'margen_contribucion_porcentaje': 0,
            'cobertura_actual_porcentaje': 0,
            'estado': 'sin_datos',
            'diferencia': -costos_fijos
        }
    
    # Ratio de costos variables sobre ventas
    ratio_costos_variables = costos_variables / ventas
    
    # Margen de contribución = 1 - ratio_costos_variables
    margen_contribucion = 1 - ratio_costos_variables
    
    # Si el margen de contribución es 0 o negativo, no hay punto de equilibrio alcanzable
    if margen_contribucion <= 0:
        return {
            'punto_equilibrio_pesos': None,
            'costos_fijos': costos_fijos,
            'costos_variables': costos_variables,
            'margen_contribucion_porcentaje': round(margen_contribucion * 100, 1),
            'cobertura_actual_porcentaje': 0,
            'estado': 'inalcanzable',
            'diferencia': ventas - costos_fijos - costos_variables
        }
    
    # Punto de equilibrio en pesos
    punto_equilibrio = costos_fijos / margen_contribucion
    
    # Porcentaje de cobertura actual (ventas / punto de equilibrio)
    cobertura = (ventas / punto_equilibrio * 100) if punto_equilibrio > 0 else 0
    
    # Diferencia respecto al punto de equilibrio
    diferencia = ventas - punto_equilibrio
    
    # Estado: por_debajo, en_equilibrio, por_encima
    if diferencia < -100:
        estado = 'por_debajo'
    elif diferencia > 100:
        estado = 'por_encima'
    else:
        estado = 'en_equilibrio'
    
    return {
        'punto_equilibrio_pesos': round(punto_equilibrio, 2),
        'costos_fijos': round(costos_fijos, 2),
        'costos_variables': round(costos_variables, 2),
        'margen_contribucion_porcentaje': round(margen_contribucion * 100, 1),
        'cobertura_actual_porcentaje': round(cobertura, 1),
        'estado': estado,
        'diferencia': round(diferencia, 2),
        'ventas_faltantes': round(abs(diferencia), 2) if diferencia < 0 else 0,
        'excedente': round(diferencia, 2) if diferencia > 0 else 0
    }


def calculate_gao(ventas, costos_variables, resultado_operativo):
    """
    Calcula el Grado de Apalancamiento Operativo (GAO).

    GAO = Margen de Contribución Total / Resultado Operativo
    Margen de Contribución Total = Ventas - Costos Variables
    """
    if ventas <= 0:
        return {
            'gao': None,
            'margen_contribucion_total': 0.0,
            'resultado_operativo': resultado_operativo,
            'interpretacion': None,
            'recomendacion': None,
            'estado': 'sin_datos'
        }

    margen_contribucion_total = ventas - costos_variables

    if margen_contribucion_total <= 0:
        return {
            'gao': None,
            'margen_contribucion_total': round(margen_contribucion_total, 2),
            'resultado_operativo': round(resultado_operativo, 2),
            'interpretacion': None,
            'recomendacion': None,
            'estado': 'margen_negativo'
        }

    if resultado_operativo <= 0:
        return {
            'gao': None,
            'margen_contribucion_total': round(margen_contribucion_total, 2),
            'resultado_operativo': round(resultado_operativo, 2),
            'interpretacion': None,
            'recomendacion': None,
            'estado': 'en_perdida'
        }

    gao = margen_contribucion_total / resultado_operativo

    if gao < 1.5:
        interpretacion = 'bajo'
        recomendacion = 'precio'
    elif gao <= 3.0:
        interpretacion = 'medio'
        recomendacion = 'equilibrado'
    else:
        interpretacion = 'alto'
        recomendacion = 'volumen'

    return {
        'gao': round(gao, 2),
        'margen_contribucion_total': round(margen_contribucion_total, 2),
        'resultado_operativo': round(resultado_operativo, 2),
        'interpretacion': interpretacion,
        'recomendacion': recomendacion,
        'estado': 'ok'
    }


def get_goals_progress(sales_data, expenses_data, payroll_data, total_ingresos):
    """Calcular progreso hacia las metas configuradas"""
    goals = ReportGoal.get_active_goals()
    result = []
    
    for goal in goals:
        current_value = 0
        
        if goal.goal_type == 'ventas':
            current_value = sales_data['total']
        elif goal.goal_type == 'rentabilidad':
            if total_ingresos > 0:
                resultado = total_ingresos - expenses_data['total'] - payroll_data['total']
                current_value = (resultado / total_ingresos) * 100
        elif goal.goal_type == 'gastos_directos':
            if total_ingresos > 0:
                current_value = (expenses_data['directos'] / total_ingresos) * 100
        elif goal.goal_type == 'gastos_indirectos':
            if total_ingresos > 0:
                current_value = (expenses_data['indirectos'] / total_ingresos) * 100
        elif goal.goal_type == 'costo_laboral':
            if total_ingresos > 0:
                current_value = (payroll_data['total'] / total_ingresos) * 100
        elif goal.goal_type == 'productividad':
            if payroll_data['horas'] > 0:
                current_value = sales_data['total'] / payroll_data['horas']
        
        target = float(goal.target_value)
        if goal.comparison_type == 'mayor_o_igual':
            progress = (current_value / target * 100) if target > 0 else 0
            on_track = current_value >= target
        else:
            progress = ((target - current_value) / target * 100) + 100 if target > 0 else 0
            on_track = current_value <= target
        
        result.append({
            'id': goal.id,
            'type': goal.goal_type,
            'target_value': target,
            'target_unit': goal.target_unit,
            'current_value': round(current_value, 2),
            'progress': min(round(progress, 1), 100),
            'on_track': on_track,
            'comparison_type': goal.comparison_type
        })
    
    return result


# ==================== METAS/GOALS ====================

@bp.route('/goals', methods=['GET'])
@token_required
@module_required('Reports')
def get_goals(current_user):
    """Listar todas las metas activas"""
    goals = ReportGoal.get_active_goals()
    return jsonify([g.to_dict() for g in goals]), 200


@bp.route('/goals', methods=['POST'])
@token_required
@module_required('Reports')
def create_goal(current_user):
    """Crear una nueva meta"""
    data = request.get_json()
    
    if not data.get('goal_type') or data['goal_type'] not in ReportGoal.GOAL_TYPES:
        return jsonify({'error': 'goal_type inválido'}), 400
    
    if not data.get('target_value'):
        return jsonify({'error': 'target_value es requerido'}), 400
    
    # Desactivar meta anterior del mismo tipo si existe
    existing = ReportGoal.query.filter(
        ReportGoal.goal_type == data['goal_type'],
        ReportGoal.is_active == True
    ).first()
    
    if existing:
        existing.is_active = False
        existing.valid_to = date.today()
    
    goal = ReportGoal(
        goal_type=data['goal_type'],
        period_type=data.get('period_type', 'mensual'),
        target_value=data['target_value'],
        target_unit=data.get('target_unit', 'monto'),
        comparison_type=data.get('comparison_type', 'mayor_o_igual'),
        valid_from=parse_date(data.get('valid_from')) or date.today(),
        valid_to=parse_date(data.get('valid_to')),
        notes=data.get('notes'),
        created_by_id=current_user.id
    )
    
    db.session.add(goal)
    db.session.commit()
    
    return jsonify(goal.to_dict()), 201


@bp.route('/goals/<int:goal_id>', methods=['PUT'])
@token_required
@module_required('Reports')
def update_goal(current_user, goal_id):
    """Actualizar una meta existente"""
    goal = ReportGoal.query.get_or_404(goal_id)
    data = request.get_json()
    
    if 'target_value' in data:
        goal.target_value = data['target_value']
    if 'period_type' in data:
        goal.period_type = data['period_type']
    if 'target_unit' in data:
        goal.target_unit = data['target_unit']
    if 'comparison_type' in data:
        goal.comparison_type = data['comparison_type']
    if 'notes' in data:
        goal.notes = data['notes']
    if 'is_active' in data:
        goal.is_active = data['is_active']
    
    db.session.commit()
    return jsonify(goal.to_dict()), 200


@bp.route('/goals/<int:goal_id>', methods=['DELETE'])
@token_required
@module_required('Reports')
def delete_goal(current_user, goal_id):
    """Desactivar una meta"""
    goal = ReportGoal.query.get_or_404(goal_id)
    goal.is_active = False
    goal.valid_to = date.today()
    db.session.commit()
    return jsonify({'message': 'Meta desactivada'}), 200


# ==================== REPORTE DE VENTAS ====================

@bp.route('/sales', methods=['GET'])
@token_required
@module_required('Reports')
def sales_report(current_user):
    """Reporte detallado de ventas con filtros"""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    tipo_venta = request.args.get('tipo_venta')
    medio_pago = request.args.get('medio_pago')
    sala = request.args.get('sala')
    camarero = request.args.get('camarero')
    
    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    
    query = Sale.query.filter(
        Sale.fecha >= start_date,
        Sale.fecha <= end_date,
        Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None)
    )
    
    if tipo_venta:
        query = query.filter(Sale.tipo_venta == tipo_venta)
    if medio_pago:
        query = query.filter(Sale.medio_pago == medio_pago)
    if sala:
        query = query.filter(Sale.sala == sala)
    if camarero:
        query = query.filter(Sale.camarero.ilike(f'%{camarero}%'))
    
    sales = query.all()
    
    # Calcular totales
    total = sum(float(s.total) for s in sales)
    count = len(sales)
    
    # Agrupar por tipo de venta
    by_type = {}
    for s in sales:
        t = s.tipo_venta or 'Sin tipo'
        if t not in by_type:
            by_type[t] = {'total': 0, 'count': 0}
        by_type[t]['total'] += float(s.total)
        by_type[t]['count'] += 1
    
    # Agrupar por medio de pago
    by_payment = {}
    for s in sales:
        p = s.medio_pago or 'Sin especificar'
        if p not in by_payment:
            by_payment[p] = {'total': 0, 'count': 0}
        by_payment[p]['total'] += float(s.total)
        by_payment[p]['count'] += 1
    
    # Agrupar por sala
    by_sala = {}
    for s in sales:
        sl = s.sala or 'Sin sala'
        if sl not in by_sala:
            by_sala[sl] = {'total': 0, 'count': 0}
        by_sala[sl]['total'] += float(s.total)
        by_sala[sl]['count'] += 1
    
    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'summary': {
            'total': total,
            'count': count,
            'ticket_promedio': round(total / count, 2) if count > 0 else 0
        },
        'by_type': by_type,
        'by_payment': by_payment,
        'by_sala': by_sala,
        'sales': [s.to_dict() for s in sales[:100]]  # Limitar a 100 registros
    }), 200


@bp.route('/sales/by-employee', methods=['GET'])
@token_required
@module_required('Reports')
def sales_by_employee(current_user):
    """Ventas agrupadas por empleado/camarero"""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    
    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    
    result = db.session.query(
        Sale.camarero,
        func.sum(Sale.total).label('total'),
        func.count(Sale.id).label('count'),
        func.avg(Sale.total).label('ticket_promedio')
    ).filter(
        Sale.fecha >= start_date,
        Sale.fecha <= end_date,
        Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None),
        Sale.camarero.isnot(None),
        Sale.camarero != ''
    ).group_by(Sale.camarero).order_by(func.sum(Sale.total).desc()).all()
    
    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'by_employee': [{
            'camarero': r.camarero,
            'total': float(r.total) if r.total else 0,
            'count': r.count,
            'ticket_promedio': round(float(r.ticket_promedio), 2) if r.ticket_promedio else 0
        } for r in result]
    }), 200


@bp.route('/sales/evolution', methods=['GET'])
@token_required
@module_required('Reports')
def sales_evolution(current_user):
    """Evolución de ventas por día"""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    
    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    
    result = db.session.query(
        Sale.fecha,
        func.sum(Sale.total).label('total'),
        func.count(Sale.id).label('count')
    ).filter(
        Sale.fecha >= start_date,
        Sale.fecha <= end_date,
        Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None)
    ).group_by(Sale.fecha).order_by(Sale.fecha).all()
    
    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'evolution': [{
            'fecha': r.fecha.isoformat(),
            'total': float(r.total) if r.total else 0,
            'count': r.count
        } for r in result]
    }), 200


@bp.route('/expenses/report', methods=['GET'])
@token_required
@module_required('Reports')
def expenses_report(current_user):
    """Reporte detallado de gastos"""
    from app.models.expense import ExpenseCategory
    
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    category_id = request.args.get('category_id', type=int)
    proveedor = request.args.get('proveedor')
    
    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    
    query = Expense.query.filter(
        Expense.fecha >= start_date,
        Expense.fecha <= end_date,
        Expense.cancelado == False
    )
    
    if category_id:
        query = query.filter(Expense.category_id == category_id)
    if proveedor:
        query = query.filter(Expense.proveedor.ilike(f'%{proveedor}%'))
    
    expenses = query.all()
    
    total = sum(float(e.importe) for e in expenses)
    
    # Clasificar en directos/indirectos usando expense_type de la categoría
    directos = 0
    indirectos = 0
    
    by_category = {}
    by_supplier = {}
    
    for e in expenses:
        cat_name = e.category_rel.name if e.category_rel else 'Sin categoría'
        expense_type = e.category_rel.expense_type if e.category_rel else 'indirecto'
        prov = e.proveedor or 'Sin proveedor'
        importe = float(e.importe)
        
        # Clasificar usando expense_type
        if expense_type == 'directo':
            directos += importe
        else:
            indirectos += importe
        
        # Agrupar por categoría
        if cat_name not in by_category:
            by_category[cat_name] = {'total': 0, 'count': 0, 'expense_type': expense_type}
        by_category[cat_name]['total'] += importe
        by_category[cat_name]['count'] += 1
        
        # Agrupar por proveedor
        if prov not in by_supplier:
            by_supplier[prov] = {'total': 0, 'count': 0}
        by_supplier[prov]['total'] += importe
        by_supplier[prov]['count'] += 1
    
    # Ordenar proveedores por total
    sorted_suppliers = sorted(by_supplier.items(), key=lambda x: x[1]['total'], reverse=True)
    
    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'summary': {
            'total': total,
            'directos': directos,
            'indirectos': indirectos,
            'count': len(expenses)
        },
        'by_category': by_category,
        'by_supplier': dict(sorted_suppliers[:20]),  # Top 20 proveedores
        'expenses': [e.to_dict() for e in expenses[:100]]
    }), 200


@bp.route('/expenses/evolution', methods=['GET'])
@token_required
@module_required('Reports')
def expenses_evolution(current_user):
    """Evolución de gastos por día"""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    
    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    
    result = db.session.query(
        Expense.fecha,
        func.sum(Expense.importe).label('total'),
        func.count(Expense.id).label('count')
    ).filter(
        Expense.fecha >= start_date,
        Expense.fecha <= end_date,
        Expense.cancelado == False
    ).group_by(Expense.fecha).order_by(Expense.fecha).all()
    
    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'evolution': [{
            'fecha': r.fecha.isoformat(),
            'total': float(r.total) if r.total else 0,
            'count': r.count
        } for r in result]
    }), 200


# ==================== BALANCE ====================

@bp.route('/balance', methods=['GET'])
@token_required
@module_required('Reports')
def balance_report(current_user):
    """Balance/Estado de resultados"""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    
    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    
    # Ingresos (ventas)
    sales_data = get_sales_metrics(start_date, end_date)
    
    # Gastos
    expenses_data = get_expenses_metrics(start_date, end_date)
    
    # Sueldos
    payroll_data = get_payroll_metrics(start_date, end_date)
    
    # Cálculos
    total_ingresos = sales_data['total']
    total_egresos = expenses_data['total'] + payroll_data['total']
    resultado_neto = total_ingresos - total_egresos
    
    margen_bruto = total_ingresos - expenses_data['directos']
    margen_bruto_pct = (margen_bruto / total_ingresos * 100) if total_ingresos > 0 else 0
    
    margen_neto_pct = (resultado_neto / total_ingresos * 100) if total_ingresos > 0 else 0
    
    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'ingresos': {
            'ventas': sales_data['total'],
            'cantidad_ventas': sales_data['count']
        },
        'egresos': {
            'gastos_directos': expenses_data['directos'],
            'gastos_indirectos': expenses_data['indirectos'],
            'sueldos': payroll_data['total'],
            'total': total_egresos
        },
        'resultado': {
            'margen_bruto': margen_bruto,
            'margen_bruto_porcentaje': round(margen_bruto_pct, 1),
            'resultado_neto': resultado_neto,
            'margen_neto_porcentaje': round(margen_neto_pct, 1)
        },
        'ratios': {
            'gastos_directos_sobre_ventas': round(expenses_data['directos'] / total_ingresos * 100, 1) if total_ingresos > 0 else 0,
            'gastos_indirectos_sobre_ventas': round(expenses_data['indirectos'] / total_ingresos * 100, 1) if total_ingresos > 0 else 0,
            'costo_laboral_sobre_ventas': round(payroll_data['total'] / total_ingresos * 100, 1) if total_ingresos > 0 else 0
        }
    }), 200


# ==================== PRODUCTIVIDAD ====================

@bp.route('/productivity', methods=['GET'])
@token_required
@module_required('Reports')
def productivity_report(current_user):
    """Métricas de productividad laboral"""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    
    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    
    # Ventas
    sales_data = get_sales_metrics(start_date, end_date)
    
    # Horas trabajadas y sueldos
    payroll_data = get_payroll_metrics(start_date, end_date)
    
    # Métricas de productividad
    ventas_por_hora = sales_data['total'] / payroll_data['horas'] if payroll_data['horas'] > 0 else 0
    costo_laboral_pct = (payroll_data['total'] / sales_data['total'] * 100) if sales_data['total'] > 0 else 0
    
    # Meta de productividad
    goal = ReportGoal.get_goal_by_type('productividad')
    meta_productividad = float(goal.target_value) if goal else 0
    
    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'ventas_total': sales_data['total'],
        'horas_trabajadas': payroll_data['horas'],
        'costo_laboral': payroll_data['total'],
        'ventas_por_hora': round(ventas_por_hora, 2),
        'costo_laboral_porcentaje': round(costo_laboral_pct, 1),
        'meta_productividad': meta_productividad,
        'cumple_meta': ventas_por_hora >= meta_productividad if meta_productividad > 0 else None
    }), 200


# ==================== PRODUCTOS ====================

SIN_CATEGORIA = 'Sin categoría'


def _product_rows(start_date, end_date):
    """Unidades y facturación por (producto, variante, categoría) de las ventas cerradas del rango."""
    return db.session.query(
        SaleItem.product_name,
        SaleItem.variant_name,
        SaleItem.category_name,
        func.sum(SaleItem.quantity).label('unidades'),
        func.sum(SaleItem.total).label('facturacion'),
    ).join(Sale, SaleItem.sale_id == Sale.id).filter(
        Sale.fecha >= start_date,
        Sale.fecha <= end_date,
        Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None)
    ).group_by(SaleItem.product_name, SaleItem.variant_name, SaleItem.category_name).all()


def _abc_class(cumulative_pct, is_first):
    if is_first or cumulative_pct <= 80:
        return 'A'
    return 'B' if cumulative_pct <= 95 else 'C'


def _compare_months(args):
    from app.services.reports_products_compare import parse_month
    try:
        return parse_month(args.get('month_a')), parse_month(args.get('month_b'))
    except ValueError:
        return None


@bp.route('/products/compare', methods=['GET'])
@token_required
@module_required('Reports')
def products_compare(current_user):
    """Ventas por producto de dos meses (month_a, month_b en YYYY-MM)."""
    from app.services import reports_products_compare
    months = _compare_months(request.args)
    if months is None:
        return jsonify({'error': 'Mes inválido, usá YYYY-MM'}), 400
    return jsonify(reports_products_compare.compare(*months)), 200


@bp.route('/products/compare/daily', methods=['GET'])
@token_required
@module_required('Reports')
def products_compare_daily(current_user):
    """Detalle día por día de un producto (key) en los dos meses."""
    from app.services import reports_products_compare
    months = _compare_months(request.args)
    key = request.args.get('key')
    if months is None or not key:
        return jsonify({'error': 'Indicá el producto y dos meses válidos (YYYY-MM)'}), 400
    return jsonify(reports_products_compare.daily(key, *months)), 200


@bp.route('/products', methods=['GET'])
@token_required
@module_required('Reports')
def products_report(current_user):
    """Ventas por producto y categoría, con clase ABC, variación contra el período anterior y cobertura."""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))

    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    period_length = (end_date - start_date).days + 1
    prev_end_date = start_date - timedelta(days=1)
    prev_start_date = prev_end_date - timedelta(days=period_length - 1)

    rows = _product_rows(start_date, end_date)
    previous = {(r.product_name, r.variant_name, r.category_name): float(r.facturacion or 0)
                for r in _product_rows(prev_start_date, prev_end_date)}

    total_facturacion = sum(float(r.facturacion or 0) for r in rows)
    total_unidades = sum(float(r.unidades or 0) for r in rows)

    products = []
    cumulative = 0.0
    for i, r in enumerate(sorted(rows, key=lambda r: float(r.facturacion or 0), reverse=True)):
        facturacion = float(r.facturacion or 0)
        unidades = float(r.unidades or 0)
        porcentaje = facturacion / total_facturacion * 100 if total_facturacion > 0 else 0
        cumulative += porcentaje
        anterior = previous.get((r.product_name, r.variant_name, r.category_name))
        products.append({
            'producto': r.product_name,
            'variante': r.variant_name,
            'categoria': r.category_name or SIN_CATEGORIA,
            'unidades': round(unidades, 3),
            'facturacion': round(facturacion, 2),
            'precio_promedio': round(facturacion / unidades, 2) if unidades else 0,
            'porcentaje': round(porcentaje, 1),
            'clase': _abc_class(round(cumulative, 4), i == 0),
            'facturacion_anterior': round(anterior, 2) if anterior is not None else None,
            'variacion': round((facturacion - anterior) / anterior * 100, 1) if anterior else None,
        })

    categories = {}
    for p in products:
        c = categories.setdefault(p['categoria'], {'categoria': p['categoria'], 'unidades': 0.0,
                                                   'facturacion': 0.0, 'productos': 0})
        c['unidades'] += p['unidades']
        c['facturacion'] += p['facturacion']
        c['productos'] += 1
    by_category = sorted(categories.values(), key=lambda c: c['facturacion'], reverse=True)
    for c in by_category:
        c['facturacion'] = round(c['facturacion'], 2)
        c['unidades'] = round(c['unidades'], 3)
        c['porcentaje'] = round(c['facturacion'] / total_facturacion * 100, 1) if total_facturacion > 0 else 0

    sales_filter = (Sale.fecha >= start_date, Sale.fecha <= end_date, Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None))
    sales_data = get_sales_metrics(start_date, end_date)
    ventas_con_detalle = db.session.query(func.count(func.distinct(Sale.id))).join(
        SaleItem, SaleItem.sale_id == Sale.id).filter(*sales_filter).scalar() or 0

    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'summary': {
            'unidades': round(total_unidades, 3),
            'facturacion': round(total_facturacion, 2),
            'productos': len(products),
            'ventas_total': sales_data['count'],
            'ventas_con_detalle': ventas_con_detalle,
            'facturacion_ventas': sales_data['total'],
            'cobertura_ventas_pct': round(ventas_con_detalle / sales_data['count'] * 100, 1)
            if sales_data['count'] else 0,
            'cobertura_monto_pct': round(total_facturacion / sales_data['total'] * 100, 1)
            if sales_data['total'] else 0,
        },
        'by_category': by_category,
        'by_product': products,
    }), 200


# ==================== CATEGORÍAS DE GASTOS ====================

@bp.route('/expense-categories', methods=['GET'])
@token_required
@module_required('Reports')
def get_expense_categories(current_user):
    """Listar categorías de gastos"""
    categories = ExpenseCategory.query.filter_by(is_active=True).all()
    return jsonify([c.to_dict() for c in categories]), 200


@bp.route('/expense-categories', methods=['POST'])
@token_required
@module_required('Reports')
def create_expense_category(current_user):
    """Crear categoría de gasto"""
    data = request.get_json()
    
    if not data.get('name'):
        return jsonify({'error': 'name es requerido'}), 400
    
    if ExpenseCategory.query.filter_by(name=data['name']).first():
        return jsonify({'error': 'Ya existe una categoría con ese nombre'}), 400
    
    category = ExpenseCategory(
        name=data['name'],
        description=data.get('description'),
        expense_type=data.get('expense_type', 'indirecto')
    )
    
    db.session.add(category)
    db.session.commit()
    
    return jsonify(category.to_dict()), 201


@bp.route('/expense-categories/<int:category_id>', methods=['PUT'])
@token_required
@module_required('Reports')
def update_expense_category(current_user, category_id):
    """Actualizar categoría de gasto"""
    category = ExpenseCategory.query.get_or_404(category_id)
    data = request.get_json()
    
    if 'name' in data:
        category.name = data['name']
    if 'description' in data:
        category.description = data['description']
    if 'expense_type' in data:
        category.expense_type = data['expense_type']
    if 'is_active' in data:
        category.is_active = data['is_active']
    if 'fudo_category_id' in data:
        raw = data['fudo_category_id']
        fudo_category_id = str(raw).strip() if raw not in (None, '') else None
        if fudo_category_id:
            previous = ExpenseCategory.query.filter(ExpenseCategory.fudo_category_id == fudo_category_id,
                                                    ExpenseCategory.id != category.id).first()
            if previous:
                previous.fudo_category_id = None
                db.session.flush()
        category.fudo_category_id = fudo_category_id
    
    db.session.commit()
    return jsonify(category.to_dict()), 200


# ==================== TIME ANALYSIS ====================

def distribute_shift_hours(start_time, end_time):
    """
    Distribuye las horas de un turno entre franjas horarias.
    Retorna dict {hora: fraccion_horas}.
    Ejemplo: start=16:00, end=17:45 → {16: 1.0, 17: 0.75}
    Maneja turnos que cruzan medianoche.
    """
    start_min = start_time.hour * 60 + start_time.minute
    end_min = end_time.hour * 60 + end_time.minute

    if end_min <= start_min:
        end_min += 24 * 60

    slots = {}
    current_min = start_min

    while current_min < end_min:
        hora = (current_min // 60) % 24
        minutos_hasta_fin_hora = 60 - (current_min % 60)
        minutos_restantes = end_min - current_min
        fraccion_min = min(minutos_hasta_fin_hora, minutos_restantes)
        slots[hora] = slots.get(hora, 0) + fraccion_min / 60.0
        current_min += fraccion_min

    return slots


def _days_in_range_by_dow(start_date, end_date):
    """Cuenta cuántas veces aparece cada día de semana (0=lunes) en el rango."""
    counts = {i: 0 for i in range(7)}
    current = start_date
    while current <= end_date:
        counts[current.weekday()] += 1
        current += timedelta(days=1)
    return counts


DOW_NAMES = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']


def get_sales_by_weekday(start_date, end_date):
    """Ventas agrupadas por día de semana (0=lunes … 6=domingo)."""
    import sqlalchemy

    days_in_range = _days_in_range_by_dow(start_date, end_date)

    # Día de semana del día comercial (Sale.fecha), el mismo que usa el dashboard:
    # una mesa cerrada a la 1 de la madrugada del sábado cuenta para el viernes.
    dow_expr = func.extract('dow', Sale.fecha)
    rows = db.session.query(
        dow_expr.label('dow_pg'),
        func.sum(Sale.total).label('sum_ventas'),
        func.count(Sale.id).label('count_ventas')
    ).filter(
        Sale.fecha >= start_date,
        Sale.fecha <= end_date,
        Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None)
    ).group_by(dow_expr).all()

    # Convert DOW: extract('dow') returns 0=Sunday in both SQLite and PostgreSQL
    # Convert to Python convention: 0=Monday
    by_dow = {i: {'sum_ventas': 0.0, 'count_ventas': 0} for i in range(7)}
    for row in rows:
        py_dow = (int(row.dow_pg) - 1) % 7  # 0(Sun)->6, 1(Mon)->0, ..., 6(Sat)->5
        by_dow[py_dow]['sum_ventas'] = float(row.sum_ventas or 0)
        by_dow[py_dow]['count_ventas'] = row.count_ventas or 0

    output = []
    for dow in range(7):
        dias = days_in_range[dow]
        sum_v = by_dow[dow]['sum_ventas']
        output.append({
            'dow': dow,
            'nombre': DOW_NAMES[dow],
            'sum_ventas': round(sum_v, 2),
            'count_ventas': by_dow[dow]['count_ventas'],
            'promedio_ventas': round(sum_v / dias, 2) if dias > 0 else 0,
            'dias_en_rango': dias
        })
    return output


def get_sales_by_hour(start_date, end_date):
    """Ventas agrupadas por hora del día (0–23), en hora local Argentina (UTC-3)."""
    local_cerrada = Sale.cerrada + text("INTERVAL '-3 hours'")
    hour_expr = func.extract('hour', local_cerrada)
    rows = db.session.query(
        hour_expr.label('hora'),
        func.sum(Sale.total).label('sum_ventas'),
        func.count(Sale.id).label('count_ventas')
    ).filter(
        Sale.fecha >= start_date,
        Sale.fecha <= end_date,
        Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None),
        Sale.cerrada.isnot(None)
    ).group_by(hour_expr).order_by(hour_expr).all()

    output = []
    for row in rows:
        sum_v = float(row.sum_ventas or 0)
        count_v = row.count_ventas or 0
        output.append({
            'hora': int(row.hora),
            'sum_ventas': round(sum_v, 2),
            'count_ventas': count_v,
            'promedio_ventas': round(sum_v / count_v, 2) if count_v > 0 else 0
        })
    return output


def _build_labor_lookups(start_date, end_date):
    """
    Construye estructuras de lookup para el cálculo de costo laboral real:
    - employee_rates: {employee_id: (base_rate, sunday_mult, holiday_mult)} desde JobPosition
    - holiday_dates: set de fechas que son feriados en el período
    Usa JobPosition.hourly_rate (igual que el resto de la app: time_tracking, payroll).
    """
    from app.models.ml_tracking import Holiday
    from app.models.employee import Employee

    employees = Employee.query.options(
        db.joinedload(Employee.job_position)
    ).all()
    employee_rates = {}
    for emp in employees:
        jp = emp.job_position
        base_rate = float(jp.hourly_rate) if jp and jp.hourly_rate else 0.0
        sunday_mult = float(jp.sunday_rate_multiplier) if jp and jp.sunday_rate_multiplier else 1.0
        holiday_mult = float(jp.holiday_rate_multiplier) if jp and jp.holiday_rate_multiplier else 1.0
        employee_rates[emp.id] = (base_rate, sunday_mult, holiday_mult)

    holidays = Holiday.query.filter(
        Holiday.date >= start_date,
        Holiday.date <= end_date
    ).all()
    holiday_dates = {h.date for h in holidays}

    return employee_rates, holiday_dates


def _shift_effective_rate(shift, employee_rates, holiday_dates):
    """
    Tarifa efectiva de un turno: base_rate del JobPosition con multiplicador
    de domingo o feriado según corresponda.
    """
    base_rate, sunday_mult, holiday_mult = employee_rates.get(shift.employee_id, (0.0, 1.0, 1.0))

    is_sunday = shift.shift_date.weekday() == 6
    is_holiday = shift.shift_date in holiday_dates

    if is_holiday:
        return base_rate * holiday_mult
    if is_sunday:
        return base_rate * sunday_mult
    return base_rate


def get_labor_by_weekday(start_date, end_date, employee_rates, holiday_dates):
    """Costo laboral por día de semana (0=lunes … 6=domingo), con tarifa real por turno."""
    days_in_range = _days_in_range_by_dow(start_date, end_date)

    shifts = Shift.query.filter(
        Shift.shift_date >= start_date,
        Shift.shift_date <= end_date
    ).all()

    by_dow = {i: {'sum_horas': 0.0, 'sum_costo': 0.0} for i in range(7)}
    for shift in shifts:
        dow = shift.shift_date.weekday()
        horas = float(shift.hours)
        rate = _shift_effective_rate(shift, employee_rates, holiday_dates)
        by_dow[dow]['sum_horas'] += horas
        by_dow[dow]['sum_costo'] += horas * rate

    output = []
    for dow in range(7):
        dias = days_in_range[dow]
        output.append({
            'dow': dow,
            'nombre': DOW_NAMES[dow],
            'sum_horas': round(by_dow[dow]['sum_horas'], 2),
            'sum_costo': round(by_dow[dow]['sum_costo'], 2),
            'promedio_horas': round(by_dow[dow]['sum_horas'] / dias, 2) if dias > 0 else 0,
            'promedio_costo': round(by_dow[dow]['sum_costo'] / dias, 2) if dias > 0 else 0,
            'dias_en_rango': dias
        })
    return output


def get_labor_by_hour(start_date, end_date, employee_rates, holiday_dates):
    """Costo laboral por franja horaria, con tarifa real por turno (incluye multiplicador dom/feriado)."""
    total_dias = (end_date - start_date).days + 1

    shifts = Shift.query.filter(
        Shift.shift_date >= start_date,
        Shift.shift_date <= end_date
    ).all()

    by_hour = {}
    for shift in shifts:
        rate = _shift_effective_rate(shift, employee_rates, holiday_dates)
        slots = distribute_shift_hours(shift.start_time, shift.end_time)
        for hora, fraccion in slots.items():
            if hora not in by_hour:
                by_hour[hora] = {'sum_horas': 0.0, 'sum_costo': 0.0}
            by_hour[hora]['sum_horas'] += fraccion
            by_hour[hora]['sum_costo'] += fraccion * rate

    output = []
    for hora in sorted(by_hour.keys()):
        output.append({
            'hora': hora,
            'sum_horas': round(by_hour[hora]['sum_horas'], 2),
            'sum_costo': round(by_hour[hora]['sum_costo'], 2),
            'promedio_horas': round(by_hour[hora]['sum_horas'] / total_dias, 2),
            'promedio_costo': round(by_hour[hora]['sum_costo'] / total_dias, 2)
        })
    return output


@bp.route('/time-analysis', methods=['GET'])
@token_required
@module_required('Reports')
def time_analysis(current_user):
    """Análisis de ventas y costo laboral por día de semana y hora."""
    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))

    if not start_date:
        start_date, end_date = get_period_dates('mensual')
    if not end_date:
        end_date = date.today()

    employee_rates, holiday_dates = _build_labor_lookups(start_date, end_date)

    sales_wd = get_sales_by_weekday(start_date, end_date)
    sales_hr = get_sales_by_hour(start_date, end_date)
    labor_wd = get_labor_by_weekday(start_date, end_date, employee_rates, holiday_dates)
    labor_hr = get_labor_by_hour(start_date, end_date, employee_rates, holiday_dates)

    # Tasa efectiva promedio para mostrar en el header (costo total / horas totales)
    total_costo = sum(row['sum_costo'] for row in labor_wd)
    total_horas = sum(row['sum_horas'] for row in labor_wd)
    tasa_horaria = total_costo / total_horas if total_horas > 0 else 0

    cross = []
    for i in range(7):
        ventas = sales_wd[i]['sum_ventas']
        costo = labor_wd[i]['sum_costo']
        cross.append({
            'dow': i,
            'nombre': DOW_NAMES[i],
            'sum_ventas': ventas,
            'sum_costo': costo,
            'ratio': round(costo / ventas, 4) if ventas > 0 else None
        })

    return jsonify({
        'period': {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        },
        'tasa_horaria': round(tasa_horaria, 2),
        'by_weekday': {
            'ventas': sales_wd,
            'labor': labor_wd,
            'cross': cross
        },
        'by_hour': {
            'ventas': sales_hr,
            'labor': labor_hr
        }
    }), 200


# ==================== PRODUCCIÓN: PRONÓSTICO POR TURNO ====================

from app.models.ml_tracking import Holiday  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.models.product_variant import ProductVariant  # noqa: E402
from app.models.production import ProductComponent, ProductionSettings, SalesDayPart  # noqa: E402
from app.services import production_forecast as pf  # noqa: E402
from app.utils.timezone_utils import get_current_date_argentina  # noqa: E402
from dateutil.relativedelta import relativedelta  # noqa: E402

WEEKS_LOOKBACK_DAYS = 7 * 53  # búsqueda de días iguales de la semana (hasta 52 semanas atrás)
HOLIDAY_TYPES = ('national', 'local')


def _holidays(start, end):
    """Feriados (no eventos especiales) del rango, por fecha → nombre."""
    rows = Holiday.query.filter(Holiday.date >= start, Holiday.date <= end,
                                or_(Holiday.type.in_(HOLIDAY_TYPES), Holiday.type.is_(None))).all()
    return {h.date: h.name for h in rows}


def _forecast_lines(start, end):
    """Líneas vendidas, días con ventas y nombres para mostrar por key, de las ventas cerradas del rango."""
    sale_days = {row.fecha for row in db.session.query(Sale.fecha).filter(
        Sale.fecha >= start, Sale.fecha <= end, Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None)).distinct()}
    rows = db.session.query(
        Sale.fecha, Sale.cerrada, Sale.creacion, SaleItem.product_variant_id, SaleItem.product_name,
        SaleItem.variant_name, SaleItem.category_name, SaleItem.quantity,
    ).join(Sale, SaleItem.sale_id == Sale.id).filter(
        Sale.fecha >= start, Sale.fecha <= end, Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None)
    ).order_by(Sale.fecha).all()
    lines, labels = [], {}
    for row in rows:
        if row.product_variant_id:
            key = ('v', row.product_variant_id)
        else:
            key = ('n', row.product_name, row.variant_name, row.category_name)
        labels[key] = (row.product_name, row.variant_name, row.category_name)  # el más reciente gana
        lines.append(pf.SoldLine(fecha=row.fecha, moment_utc=row.cerrada or row.creacion, key=key,
                                 quantity=Decimal(row.quantity), variant_id=row.product_variant_id))
    return lines, sale_days, labels


def _active_components():
    components = {}
    for c in ProductComponent.query.filter_by(is_active=True).all():
        components.setdefault(c.variant_id, []).append((c.component_variant_id, Decimal(c.quantity)))
    return components


def _catalog_label(variant_id):
    variant = db.session.get(ProductVariant, variant_id)
    if variant is None:
        return ('Producto sin nombre', None, None)
    product = db.session.get(Product, variant.product_id)
    category = product.category.name if product and getattr(product, 'category', None) else None
    return (product.name if product else 'Producto sin nombre', variant.name, category)


def _coverage(days):
    if not days:
        return {'ventas_con_detalle': 0, 'ventas_total': 0}
    base = Sale.query.filter(Sale.fecha.in_(days), Sale.estado == 'Cerrada', Sale.dinner_event_id.is_(None))
    with_items = base.filter(Sale.items.any()).count()
    return {'ventas_con_detalle': with_items, 'ventas_total': base.count()}


@bp.route('/production-forecast', methods=['GET'])
@token_required
@module_required('Reports')
def production_forecast(current_user):
    """Unidades esperadas por producto y turno para un día (por defecto mañana), con combos abiertos."""
    raw_date = request.args.get('date')
    target = parse_date(raw_date) if raw_date else get_current_date_argentina() + timedelta(days=1)
    if target is None:
        return jsonify({'error': 'Fecha inválida, usá YYYY-MM-DD'}), 400
    settings = ProductionSettings.get()
    db.session.commit()
    parts_rows = SalesDayPart.query.filter_by(is_active=True).order_by(SalesDayPart.position).all()
    parts = [pf.DayPart(p.id, p.name, p.start_time, p.end_time) for p in parts_rows]

    start = min(target - timedelta(days=WEEKS_LOOKBACK_DAYS),
                target - relativedelta(months=settings.holiday_window_months))
    holiday_names = _holidays(start, target)
    holidays = set(holiday_names)
    # Solo días completos: el de hoy todavía tiene ventas a medias.
    last_complete = min(target, get_current_date_argentina()) - timedelta(days=1)
    lines, sale_days, labels = _forecast_lines(start, last_complete)
    lines = pf.expand_components(lines, _active_components())

    days = pf.comparable_days(target, sale_days, holidays, settings.comparable_weeks,
                              settings.holiday_window_months)
    result = pf.forecast(lines, days, parts)
    weekly = pf.weekday_averages(lines, sale_days, holidays, target, settings.comparable_weeks,
                                 settings.holiday_window_months)

    products = []
    for key, values in result.items():
        name, variant, category = labels.get(key) or _catalog_label(key[1])
        products.append({
            'key': ':'.join(str(k) for k in key),
            'producto': name, 'variante': variant, 'categoria': category or SIN_CATEGORIA,
            'total': values['total'],
            'por_turno': {str(pid): v for pid, v in values['por_turno'].items()},
            'fuera_de_turno': values['fuera_de_turno'], 'desde_combos': values['desde_combos'],
            'semana': {str(k): v for k, v in weekly.get(key, {}).items()},
        })
    products.sort(key=lambda p: (p['categoria'], -p['total'], p['producto']))

    return jsonify({
        'date': target.isoformat(),
        'is_holiday': target in holidays,
        'holiday_name': holiday_names.get(target),
        'day_parts': [p.to_dict() for p in parts_rows],
        'based_on': [d.isoformat() for d in days],
        'settings': {'comparable_weeks': settings.comparable_weeks,
                     'holiday_window_months': settings.holiday_window_months},
        'coverage': _coverage(days),
        'products': products,
    }), 200


def _parse_hhmm(value, label):
    try:
        return datetime.strptime(str(value), '%H:%M').time()
    except (TypeError, ValueError):
        raise ValueError(f'{label}: la hora tiene que ser HH:MM')


def _bounded_int(value, label, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label} tiene que ser un número')
    if not low <= number <= high:
        raise ValueError(f'{label} tiene que estar entre {low} y {high}')
    return number


def _production_settings_payload():
    settings = ProductionSettings.get()
    parts = SalesDayPart.query.order_by(SalesDayPart.position, SalesDayPart.id).all()
    return {'comparable_weeks': settings.comparable_weeks, 'holiday_window_months': settings.holiday_window_months,
            'day_parts': [p.to_dict() for p in parts]}


@bp.route('/production-settings', methods=['GET'])
@token_required
@module_required('Reports')
def get_production_settings(current_user):
    payload = _production_settings_payload()
    db.session.commit()
    return jsonify(payload), 200


@bp.route('/production-settings', methods=['PUT'])
@token_required
@module_required('Reports')
def update_production_settings(current_user):
    """Actualiza semanas, meses de feriados y turnos. Los turnos no se borran: se desactivan."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('day_parts', []), list):
        return jsonify({'error': 'Cuerpo inválido'}), 400
    try:
        weeks = _bounded_int(data.get('comparable_weeks'), 'Semanas a comparar', 1, 26)
        months = _bounded_int(data.get('holiday_window_months'), 'Meses de feriados', 1, 36)
        parsed = []
        seen_ids, seen_names = set(), set()
        for index, raw in enumerate(data.get('day_parts', [])):
            if not isinstance(raw, dict):
                raise ValueError(f'Turno {index + 1}: formato inválido')
            name = str(raw.get('name') or '').strip()[:50]
            if not name:
                raise ValueError(f'Turno {index + 1}: falta el nombre')
            part_id = raw.get('id')
            if part_id is not None and (not isinstance(part_id, int) or isinstance(part_id, bool)):
                raise ValueError(f'{name}: id de turno inválido')
            if part_id is not None and part_id in seen_ids:
                raise ValueError(f'{name}: el turno viene repetido')
            if name.casefold() in seen_names:
                raise ValueError(f'Hay dos turnos llamados {name}')
            seen_ids.add(part_id)
            seen_names.add(name.casefold())
            start = _parse_hhmm(raw.get('start'), name)
            end = _parse_hhmm(raw.get('end'), name)
            if start >= end:
                raise ValueError(f'{name}: el inicio tiene que ser anterior al fin')
            parsed.append({'id': part_id, 'name': name, 'start': start, 'end': end,
                           'is_active': bool(raw.get('is_active', True)), 'position': index})
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    existing = {p.id: p for p in SalesDayPart.query.all()}
    if any(p['id'] is not None and p['id'] not in existing for p in parsed):
        return jsonify({'error': 'Turno inexistente'}), 400
    sent_ids = {p['id'] for p in parsed if p['id'] is not None}
    active = [(p['name'], p['start'], p['end']) for p in parsed if p['is_active']]
    active += [(p.name, p.start_time, p.end_time) for pid, p in existing.items()
               if pid not in sent_ids and p.is_active]
    active.sort(key=lambda item: item[1])
    for (name_a, _start_a, end_a), (name_b, start_b, _end_b) in zip(active, active[1:]):
        if start_b < end_a:
            return jsonify({'error': f'{name_b} se superpone con {name_a}'}), 400

    now = datetime.utcnow()
    settings = ProductionSettings.get()
    if (settings.comparable_weeks, settings.holiday_window_months) != (weeks, months):
        settings.comparable_weeks, settings.holiday_window_months = weeks, months
        settings.updated_by, settings.updated_at = current_user.id, now
    for item in parsed:
        part = existing.get(item['id']) or SalesDayPart()
        values = (item['name'], item['start'], item['end'], item['is_active'], item['position'])
        if part.id is None or (part.name, part.start_time, part.end_time, part.is_active, part.position) != values:
            part.name, part.start_time, part.end_time, part.is_active, part.position = values
            part.updated_by, part.updated_at = current_user.id, now
            db.session.add(part)
    db.session.commit()
    return jsonify(_production_settings_payload()), 200


# ==================== VOUCHERS ====================

@bp.route('/vouchers', methods=['GET'])
@token_required
@module_required('Reports')
def vouchers_report(current_user):
    """Campañas de vouchers canjeados en el período: gasto de los tickets y costo real."""
    from app.services.vouchers import economics

    start_date = parse_date(request.args.get('start_date'))
    end_date = parse_date(request.args.get('end_date'))
    if not start_date or not end_date:
        start_date, end_date = get_period_dates('mensual')
    return jsonify(economics.report(start_date, end_date)), 200
