from flask import Blueprint, request, jsonify, Response
from app.extensions import db
from app.models.sale import Sale
from app.services.pos.in_progress import in_progress_sales
from app.utils.jwt_utils import token_required
from app.utils.decorators import module_required
from datetime import datetime, date, timedelta
from sqlalchemy import String, cast, func, extract
import csv
import io
import logging

logger = logging.getLogger(__name__)
import pytz

bp = Blueprint('sales', __name__, url_prefix='/api/v1/sales')

@bp.route('/in-progress', methods=['GET'])
@token_required
@module_required('Sales')
def get_sales_in_progress(current_user):
    """Ventas del POS abiertas o con la cuenta pedida (aún no están en `sales`)."""
    return jsonify(in_progress_sales()), 200


@bp.route('', methods=['GET'])
@token_required
@module_required('Sales')
def get_sales(current_user):
    """Get sales with optional filtering"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    estado = request.args.get('estado')
    tipo_venta = request.args.get('tipo_venta')
    origen = request.args.get('origen')
    facturacion = request.args.get('facturacion')
    medio_pago = (request.args.get('medio_pago') or '').strip()
    
    query = Sale.query
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            query = query.filter(Sale.fecha >= fecha_desde_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_desde inválido. Use YYYY-MM-DD'}), 400
    
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            query = query.filter(Sale.fecha <= fecha_hasta_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_hasta inválido. Use YYYY-MM-DD'}), 400
    
    if estado:
        query = query.filter(Sale.estado == estado)
    
    if tipo_venta:
        query = query.filter(Sale.tipo_venta == tipo_venta)
    
    if origen:
        query = query.filter(Sale.origen == origen)

    if facturacion in ('sin_factura', 'con_factura'):
        # Solo las ventas del POS se facturan desde Galia; id_origen es el id de la venta del POS.
        invoiced = _invoiced_sale_ids()
        query = query.filter(Sale.source == 'galia')
        query = query.filter(Sale.id_origen.in_(invoiced) if facturacion == 'con_factura'
                             else ~Sale.id_origen.in_(invoiced))

    if medio_pago:
        query = query.filter(_paid_with(medio_pago))
    
    total = query.count()
    sales = query.order_by(Sale.fecha.desc(), Sale.creacion.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'sales': _with_billing(sales.items),
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': sales.pages
    }), 200


def _invoiced_sale_ids():
    """Ids (como texto, para comparar con id_origen) de ventas del POS con alguna factura vigente."""
    from app.models import Invoice
    credit = db.aliased(Invoice)
    cancelled = db.session.query(credit.id).filter(credit.related_invoice_id == Invoice.id,
                                                   credit.status == 'authorized').exists()
    return db.session.query(cast(Invoice.sale_id, String)).filter(
        Invoice.kind == 'invoice', Invoice.status == 'authorized', Invoice.sale_id.isnot(None), ~cancelled)


MIXTO = 'Mixto'


def _paid_with(method_name):
    """Ventas en las que se usó `method_name`, solo o junto con otros medios.

    Una venta con varios medios queda en `sales.medio_pago` como 'Mixto'; el detalle está en los pagos
    de Fudo (`sale_payments`) o en los del POS (`pos_payments`, ligados por `id_origen`).
    Elegir 'Mixto' trae solo las ventas pagadas con más de un medio.
    """
    from app.models import PosPayment, SalePayment
    if method_name == MIXTO:
        return Sale.medio_pago == MIXTO
    fudo = db.session.query(SalePayment.id).filter(SalePayment.sale_id == Sale.id,
                                                   SalePayment.method_name == method_name).exists()
    pos = db.session.query(cast(PosPayment.sale_id, String)).filter(PosPayment.method_name == method_name,
                                                                   PosPayment.cancelled_at.is_(None))
    return db.or_(Sale.medio_pago == method_name, fudo,
                  db.and_(Sale.source == 'galia', Sale.id_origen.in_(pos)))


def _payment_method_options():
    """Medios de pago para el filtro: los de las ventas y los de cada pago, con 'Mixto' al final."""
    from app.models import PosPayment, SalePayment
    names = {m for (m,) in db.session.query(Sale.medio_pago).distinct()}
    names |= {m for (m,) in db.session.query(SalePayment.method_name).distinct()}
    names |= {m for (m,) in db.session.query(PosPayment.method_name).filter(PosPayment.cancelled_at.is_(None)).distinct()}
    has_mixed = MIXTO in names
    names = sorted((n for n in names if n and n != MIXTO), key=str.lower)
    return names + [MIXTO] if has_mixed else names


def _form_payment_methods():
    """Medios que se pueden elegir al cargar o editar una venta a mano: los activos del POS (sin Gift card) y 'Mixto'."""
    from app.models import PaymentMethod
    methods = (PaymentMethod.query.filter(PaymentMethod.is_active.is_(True), PaymentMethod.is_gift_card.isnot(True))
               .order_by(PaymentMethod.position, PaymentMethod.id).all())
    return [m.name for m in methods] + [MIXTO]


def _checked_payment_method(value, current=None):
    """Medio de pago del formulario de Ventas, o un error.

    Vacío queda sin especificar. Al editar se acepta dejar el valor que ya tenía la venta aunque no esté
    en la lista (por ejemplo, los nombres que traía Fudo), para no reescribir el historial.
    """
    value = (value or '').strip() or None
    if value is None or value == current or value in _form_payment_methods():
        return value, None
    return None, 'Elegí un medio de pago de la lista'


def _with_billing(rows):
    """Filas del listado con `pos_sale_id` y `factura` (estado de facturación) en las ventas del POS."""
    from app.services.fiscal.invoice_service import billing_status
    pos_ids = {row.id: int(row.id_origen) for row in rows
               if row.source == 'galia' and row.id_origen and row.id_origen.isdigit()}
    status = billing_status(pos_ids.values())
    out = []
    for row in rows:
        data = row.to_dict()
        pos_id = pos_ids.get(row.id)
        data['pos_sale_id'] = pos_id
        data['factura'] = status.get(pos_id) if pos_id else None
        out.append(data)
    return out


@bp.route('/stats', methods=['GET'])
@token_required
@module_required('Sales')
def get_sales_stats(current_user):
    """Get sales statistics"""
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    
    query = Sale.query
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            query = query.filter(Sale.fecha >= fecha_desde_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_desde inválido. Use YYYY-MM-DD'}), 400
    
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            query = query.filter(Sale.fecha <= fecha_hasta_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_hasta inválido. Use YYYY-MM-DD'}), 400
    
    # Las canceladas no cuentan en totales; siguen visibles en el desglose por estado.
    por_estado_query = query
    query = query.filter(Sale.estado != 'Cancelada')
    
    total_ventas = query.count()
    total_monto = query.with_entities(func.sum(Sale.total)).scalar() or 0
    
    # Stats by tipo_venta
    por_tipo = db.session.query(
        Sale.tipo_venta,
        func.count(Sale.id).label('cantidad'),
        func.sum(Sale.total).label('total')
    ).filter(query.whereclause if query.whereclause is not None else True).group_by(Sale.tipo_venta).all()
    
    # Stats by medio_pago
    por_medio_pago = db.session.query(
        Sale.medio_pago,
        func.count(Sale.id).label('cantidad'),
        func.sum(Sale.total).label('total')
    ).filter(query.whereclause if query.whereclause is not None else True).group_by(Sale.medio_pago).all()
    
    # Stats by estado
    por_estado = db.session.query(
        Sale.estado,
        func.count(Sale.id).label('cantidad'),
        func.sum(Sale.total).label('total')
    ).filter(por_estado_query.whereclause if por_estado_query.whereclause is not None else True).group_by(Sale.estado).all()
    
    # Stats by origen
    por_origen = db.session.query(
        Sale.origen,
        func.count(Sale.id).label('cantidad'),
        func.sum(Sale.total).label('total')
    ).filter(query.whereclause if query.whereclause is not None else True).group_by(Sale.origen).all()
    
    return jsonify({
        'total_ventas': total_ventas,
        'total_monto': float(total_monto),
        'por_tipo': [{'tipo': t or 'Sin tipo', 'cantidad': c, 'total': float(tot or 0)} for t, c, tot in por_tipo],
        'por_medio_pago': [{'medio_pago': m or 'Sin especificar', 'cantidad': c, 'total': float(tot or 0)} for m, c, tot in por_medio_pago],
        'por_estado': [{'estado': e, 'cantidad': c, 'total': float(tot or 0)} for e, c, tot in por_estado],
        'por_origen': [{'origen': o or 'Directo', 'cantidad': c, 'total': float(tot or 0)} for o, c, tot in por_origen]
    }), 200


@bp.route('', methods=['POST'])
@token_required
@module_required('Sales')
def create_sale(current_user):
    """Create a new sale"""
    data = request.get_json()
    
    if not data.get('fecha'):
        return jsonify({'error': 'La fecha es requerida'}), 400
    
    try:
        fecha = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Formato de fecha inválido. Use YYYY-MM-DD'}), 400
    
    creacion = datetime.now()
    if data.get('creacion'):
        try:
            creacion = datetime.strptime(data['creacion'], '%Y-%m-%dT%H:%M:%S')
        except ValueError:
            try:
                creacion = datetime.strptime(data['creacion'], '%Y-%m-%dT%H:%M')
            except ValueError:
                pass
    
    cerrada = None
    if data.get('cerrada'):
        try:
            cerrada = datetime.strptime(data['cerrada'], '%Y-%m-%dT%H:%M:%S')
        except ValueError:
            try:
                cerrada = datetime.strptime(data['cerrada'], '%Y-%m-%dT%H:%M')
            except ValueError:
                pass
    
    medio_pago, error = _checked_payment_method(data.get('medio_pago'))
    if error:
        return jsonify({'error': error}), 400

    sale = Sale(
        external_id=data.get('external_id'),
        fecha=fecha,
        creacion=creacion,
        cerrada=cerrada,
        caja=data.get('caja'),
        estado=data.get('estado', 'Cerrada'),
        cliente=data.get('cliente'),
        mesa=data.get('mesa'),
        sala=data.get('sala'),
        personas=data.get('personas'),
        camarero=data.get('camarero'),
        medio_pago=medio_pago,
        total=data.get('total', 0),
        fiscal=data.get('fiscal', False),
        tipo_venta=data.get('tipo_venta', 'Local'),
        comentario=data.get('comentario'),
        origen=data.get('origen'),
        id_origen=data.get('id_origen')
    )
    
    db.session.add(sale)
    db.session.commit()
    
    return jsonify(sale.to_dict()), 201


@bp.route('/<int:sale_id>', methods=['GET'])
@token_required
@module_required('Sales')
def get_sale(current_user, sale_id):
    """Get a single sale by ID"""
    sale = Sale.query.get_or_404(sale_id)
    return jsonify(sale.to_dict()), 200


@bp.route('/<int:sale_id>', methods=['PUT'])
@token_required
@module_required('Sales')
def update_sale(current_user, sale_id):
    """Update a sale"""
    sale = Sale.query.get_or_404(sale_id)
    if sale.source == 'galia':
        return jsonify({'error': 'Las ventas del POS se modifican desde el POS: abrí la venta en POS > Ventas '
                                 '(ahí está Cambiar medio de pago)'}), 409
    data = request.get_json()
    
    if data.get('fecha'):
        try:
            sale.fecha = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Formato de fecha inválido'}), 400
    
    if data.get('cerrada'):
        try:
            sale.cerrada = datetime.strptime(data['cerrada'], '%Y-%m-%dT%H:%M:%S')
        except ValueError:
            try:
                sale.cerrada = datetime.strptime(data['cerrada'], '%Y-%m-%dT%H:%M')
            except ValueError:
                pass
    
    if 'medio_pago' in data:
        medio_pago, error = _checked_payment_method(data['medio_pago'], current=sale.medio_pago)
        if error:
            return jsonify({'error': error}), 400
        data['medio_pago'] = medio_pago

    updatable_fields = ['caja', 'estado', 'cliente', 'mesa', 'sala', 'personas',
                        'camarero', 'medio_pago', 'total', 'fiscal', 'tipo_venta',
                        'comentario', 'origen', 'id_origen']
    
    for field in updatable_fields:
        if field in data:
            setattr(sale, field, data[field])
    
    db.session.commit()
    return jsonify(sale.to_dict()), 200


@bp.route('/<int:sale_id>', methods=['DELETE'])
@token_required
@module_required('Sales')
def delete_sale(current_user, sale_id):
    """Anula una venta importada (borrado lógico: estado 'Cancelada')."""
    sale = Sale.query.get_or_404(sale_id)
    if sale.source == 'galia':
        return jsonify({'error': 'Las ventas del POS se modifican desde el POS'}), 409
    if sale.estado != 'Cancelada':
        sale.estado = 'Cancelada'
        logger.info(f"[AUDIT] venta {sale.id} anulada por user {current_user.id} (total {sale.total})")
        db.session.commit()
    return jsonify({'message': 'Venta anulada correctamente'}), 200


@bp.route('/import', methods=['POST'])
@token_required
@module_required('Sales')
def import_sales(current_user):
    """Import sales from CSV file"""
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
                    existing = Sale.query.filter_by(external_id=int(external_id)).first()
                    if existing:
                        results['skipped'] += 1
                        continue
                
                sale = Sale.from_csv_row(row)
                
                if not sale.fecha:
                    results['errors'].append({
                        'row': row_num,
                        'data': dict(row),
                        'errors': ['La fecha es requerida o tiene formato inválido']
                    })
                    continue
                
                db.session.add(sale)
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
@module_required('Sales')
def export_sales(current_user):
    """Export sales to CSV"""
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    
    query = Sale.query
    
    if fecha_desde:
        try:
            fecha_desde_dt = datetime.strptime(fecha_desde, '%Y-%m-%d').date()
            query = query.filter(Sale.fecha >= fecha_desde_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_desde inválido. Use YYYY-MM-DD'}), 400
    
    if fecha_hasta:
        try:
            fecha_hasta_dt = datetime.strptime(fecha_hasta, '%Y-%m-%d').date()
            query = query.filter(Sale.fecha <= fecha_hasta_dt)
        except ValueError:
            return jsonify({'error': 'Formato de fecha_hasta inválido. Use YYYY-MM-DD'}), 400
    
    sales = query.order_by(Sale.fecha.desc(), Sale.creacion.desc()).all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow([
        'Id', 'Fecha', 'Creación', 'Cerrada', 'Caja', 'Estado', 'Cliente',
        'Mesa', 'Sala', 'Personas', 'Camarero / Repartidor', 'Medio de Pago',
        'Total', 'Fiscal', 'Tipo de Venta', 'Comentario', 'Origen', 'Id. Origen'
    ])
    
    for sale in sales:
        writer.writerow([
            sale.external_id or sale.id,
            sale.fecha.strftime('%d/%m/%Y') if sale.fecha else '',
            sale.creacion.strftime('%d/%m/%Y %H:%M:%S') if sale.creacion else '',
            sale.cerrada.strftime('%d/%m/%Y %H:%M:%S') if sale.cerrada else '',
            sale.caja or '',
            sale.estado or '',
            sale.cliente or '',
            sale.mesa or '',
            sale.sala or '',
            sale.personas or '',
            sale.camarero or '',
            sale.medio_pago or '',
            sale.total or 0,
            'Si' if sale.fiscal else 'No',
            sale.tipo_venta or '',
            sale.comentario or '',
            sale.origen or '',
            sale.id_origen or ''
        ])
    
    output.seek(0)
    
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=ventas_export.csv'}
    )


@bp.route('/payment-methods', methods=['GET'])
@token_required
@module_required('Sales')
def get_form_payment_methods(current_user):
    """Opciones del desplegable Medio de pago al cargar o editar una venta."""
    return jsonify({'medios_pago': _form_payment_methods()}), 200


@bp.route('/filters', methods=['GET'])
@token_required
@module_required('Sales')
def get_filter_options(current_user):
    """Get available filter options"""
    estados = db.session.query(Sale.estado).distinct().all()
    tipos_venta = db.session.query(Sale.tipo_venta).distinct().all()
    origenes = db.session.query(Sale.origen).distinct().all()
    salas = db.session.query(Sale.sala).distinct().all()
    
    return jsonify({
        'estados': [e[0] for e in estados if e[0]],
        'tipos_venta': [t[0] for t in tipos_venta if t[0]],
        'origenes': [o[0] for o in origenes if o[0]],
        'salas': [s[0] for s in salas if s[0]],
        'medios_pago': _payment_method_options()
    }), 200
