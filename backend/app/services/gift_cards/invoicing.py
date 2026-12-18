"""Factura de la venta de una gift card.

La gift card se factura cuando se vende, con la razón social del medio con que la pagó el cliente y solo si
ese medio lo factura Galia (si lo factura otro sistema, como un posnet o Mercado Pago, ya está facturada).
El consumo con el medio "Gift card" nunca se factura (`fiscal.settings.external_method_ids`): así no se
factura dos veces la misma plata.
"""
from app.models import FiscalSettings, Invoice
from app.models.gift_cards import GiftCard
from app.models.fiscal import VOUCHER_TYPES
from app.services.fiscal import amounts, billing, invoice_service, receivers
from app.services.fiscal import settings as fiscal_settings
from app.services.gift_cards import ledger
from app.services.pos.common import parse_id
from app.services.pos.errors import PosError, not_found
from app.services.vouchers.codes import format_code
from app.extensions import db

INVOICE_STATES = ('none', 'external', 'to_invoice', 'pending', 'invoiced')


def description(card):
    return f'Gift card {format_code(card.code, ledger.PREFIX)}'


def _load(card_id):
    card = db.session.get(GiftCard, parse_id(card_id, 'La gift card'))
    if card is None:
        raise not_found('La gift card no existe')
    return card


def _credited_ids(invoice_ids):
    if not invoice_ids:
        return set()
    return {i.related_invoice_id for i in Invoice.query.filter(Invoice.related_invoice_id.in_(invoice_ids),
                                                               Invoice.status == 'authorized')}


def invoice_states(cards):
    """{id de tarjeta: {'state', 'label'}} para varias tarjetas, con dos consultas.

    state: 'none' (sin vender), 'external' (la cobró un medio que factura otro sistema), 'to_invoice',
    'pending' (factura sin confirmar con ARCA) o 'invoiced' (factura vigente)."""
    ids = [c.id for c in cards]
    invoices = (Invoice.query.filter(Invoice.gift_card_id.in_(ids), Invoice.kind == 'invoice',
                                     Invoice.status.in_(('authorized', 'pending'))).order_by(Invoice.id).all()
                if ids else [])
    credited = _credited_ids([i.id for i in invoices if i.status == 'authorized'])
    external = fiscal_settings.external_method_ids()
    result = {}
    for card in cards:
        mine = [i for i in invoices if i.gift_card_id == card.id and i.id not in credited]
        pending = next((i for i in mine if i.status == 'pending'), None)
        active = next((i for i in mine if i.status == 'authorized'), None)
        if card.activated_at is None:
            state, invoice = 'none', None
        elif pending is not None:
            state, invoice = 'pending', pending
        elif active is not None:
            state, invoice = 'invoiced', active
        elif card.payment_method_id in external:
            state, invoice = 'external', None
        else:
            state, invoice = 'to_invoice', None
        result[card.id] = {'state': state, 'label': invoice.label if invoice else None,
                           'invoice_id': invoice.id if invoice else None}
    return result


def _emitter(card):
    emitters = {e.id: e for e in FiscalSettings.query.all()}
    default = next((e for e in emitters.values() if e.is_default), None)
    return fiscal_settings.resolve_emitter(card.payment_method, emitters, default)


def preview(card_id):
    """Lo que se factura por la venta de la tarjeta, con la misma forma que la vista previa de una venta del POS
    (una entrada en 'groups', o ninguna si no queda nada para facturar)."""
    card = _load(card_id)
    info = invoice_states([card])[card.id]
    amount = card.initial_amount or 0
    emitter = _emitter(card)
    condition = emitter.iva_condition if emitter else 'monotributo'
    voucher_type = receivers.voucher_type_for(condition, 'consumidor_final')
    missing = fiscal_settings.missing(emitter)
    lines = [amounts.single_line(description(card), amount)] if card.initial_amount else []
    group = {
        'emitter_id': emitter.id if emitter else None,
        'emitter_name': emitter.display_name if emitter else None,
        'amount': f'{amount:.2f}', 'detail_mode': 'items', 'lines': lines, 'voucher_type': voucher_type,
        'letter': VOUCHER_TYPES[voucher_type][1],
        'payments': [{'id': None, 'method_name': card.payment_method.name if card.payment_method else '',
                      'amount': f'{amount:.2f}'}],
        'requires_id_from': (f'{emitter.cf_id_threshold:.2f}'
                             if emitter and emitter.cf_id_threshold is not None else None),
        'ready': not missing, 'missing': missing,
        'environment': emitter.environment if emitter else 'homologacion',
        'limit_alert': billing.limit_alert(emitter),
    }
    groups = [group] if info['state'] == 'to_invoice' and card.voided_at is None else []
    invoice = db.session.get(Invoice, info['invoice_id']) if info['invoice_id'] else None
    data = {
        'sale_id': None, 'gift_card_id': card.id, 'invoice_state': info['state'],
        'total': f'{amount:.2f}', 'amount': group['amount'] if groups else '0.00', 'groups': groups,
        **{key: group[key] for key in ('detail_mode', 'lines', 'voucher_type', 'letter', 'requires_id_from',
                                       'ready', 'missing', 'environment')},
        'active_invoice': invoice_service.invoice_to_dict(invoice) if info['state'] == 'invoiced' else None,
        'active_invoices': [invoice_service.invoice_to_dict(invoice)] if info['state'] == 'invoiced' else [],
        'pending_invoice': invoice_service.invoice_to_dict(invoice) if info['state'] == 'pending' else None,
    }
    if not groups:
        data['detail_mode'], data['lines'] = None, []
    return data


def _ready_check(card_id):
    def check():
        card = ledger.lock_card(card_id)
        if card is None:
            raise not_found('La gift card no existe')
        if card.activated_at is None:
            raise PosError('La gift card todavía no se vendió: habilitala con el monto antes de facturarla')
        if card.voided_at is not None:
            raise PosError('La gift card está anulada')
        state = invoice_states([card])[card.id]
        if state['state'] == 'invoiced':
            raise PosError(f'La gift card ya tiene la {state["label"]}')
        if state['state'] == 'pending':
            raise PosError('Hay una factura sin confirmar para esta gift card: verificala antes')
        if state['state'] == 'external':
            raise PosError(f'La gift card se cobró con {card.payment_method.name}, que factura otro sistema')
    return check


def issue(user, card_id, customer_data, print_ticket=True):
    """Factura la venta de la tarjeta por el monto cargado, con la razón social de su medio de cobro."""
    card = _load(card_id)
    if card.activated_at is None:
        raise PosError('La gift card todavía no se vendió: habilitala con el monto antes de facturarla')
    emitter = _emitter(card)
    return invoice_service.issue_without_sale(
        user, emitter.id if emitter else None, customer_data, description(card), card.initial_amount,
        _ready_check(card.id), gift_card_id=card.id, print_ticket=print_ticket)
