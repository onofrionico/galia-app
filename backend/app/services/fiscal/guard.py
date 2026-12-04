"""Bloqueos de la venta por facturas: no se anula lo que tiene una factura vigente o sin confirmar.

Solo importa modelos y errores: lo usan sale_service, payment_service y serializers sin ciclos de imports.
"""
from app.models import Invoice, InvoicePayment, PaymentMethod
from app.services.pos.errors import PosError

PENDING_MESSAGE = 'Hay una factura sin confirmar en esta venta: verificala antes'


def _active_all(sale_id):
    """Facturas vigentes de la venta (una por razón social como máximo)."""
    return [invoice for invoice in Invoice.query.filter_by(sale_id=sale_id, kind='invoice', status='authorized')
            .order_by(Invoice.id)
            if Invoice.query.filter_by(related_invoice_id=invoice.id, status='authorized').first() is None]


def _active(sale_id):
    found = _active_all(sale_id)
    return found[0] if found else None


def _pending(sale_id):
    return Invoice.query.filter_by(sale_id=sale_id, status='pending').first()


def ensure_sale_can_be_cancelled(sale):
    if _pending(sale.id) is not None:
        raise PosError(PENDING_MESSAGE)
    active = _active(sale.id)
    if active is not None:
        raise PosError(f'La venta tiene la {active.label}: anulala con una nota de crédito antes')


def ensure_payment_can_be_cancelled(payment):
    if _pending(payment.sale_id) is not None:
        raise PosError(PENDING_MESSAGE)
    for active in _active_all(payment.sale_id):
        if InvoicePayment.query.filter_by(invoice_id=active.id, payment_id=payment.id).first():
            raise PosError(f'La venta tiene la {active.label}: anulala con una nota de crédito antes')


def _summary(invoice):
    return {'id': invoice.id, 'label': invoice.label, 'status': invoice.status,
            'is_active': invoice.status == 'authorized', 'emitter_name': invoice.emitter.display_name}


def sale_invoice_summary(sale_id):
    """La factura sin confirmar o la primera vigente (None: sin facturas)."""
    invoice = _pending(sale_id) or _active(sale_id)
    return _summary(invoice) if invoice is not None else None


def sale_invoices_summary(sale_id):
    """Todas las facturas de la venta que importan en el POS: la sin confirmar y las vigentes."""
    pending = _pending(sale_id)
    return ([_summary(pending)] if pending else []) + [_summary(i) for i in _active_all(sale_id)]


def has_uninvoiced_payments(sale):
    """¿Queda algún pago que factura Galia y todavía no está en una factura vigente o sin confirmar?
    (pasa cuando una venta lleva facturas de varias razones sociales y falta emitir alguna)."""
    external = {m.id for m in PaymentMethod.query.filter_by(invoiced_externally=True)}
    candidates = {p.id for p in sale.payments if p.cancelled_at is None and p.payment_method_id not in external}
    if not candidates:
        return False
    pending = _pending(sale.id)
    covered = set()
    for invoice in ([pending] if pending else []) + _active_all(sale.id):
        covered.update(p.payment_id for p in invoice.payments)
    return bool(candidates - covered)
