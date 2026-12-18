"""Pantalla de cocina: comandas por estación, estados de los ítems y entrega.

Cada ítem confirmado de una categoría con estación de pantalla pertenece a una comanda (`kitchen_tickets`). Su
estado sale de sus horas: `prep_started_at` (en preparación), `prep_ready_at` (listo) y `delivered_at`
(entregado). La comanda toma su estado de sus ítems activos (`refresh`).

Las funciones que crean o marcan comandas desde una venta (`tickets_for_batch`, `on_void`, `on_note`) no hacen
commit: corren dentro de la transacción de la venta. Las acciones de la pantalla y del mozo hacen commit.
"""
from datetime import timedelta

from app.extensions import db
from app.models.pos import KitchenTicket, PosSale, PosSaleItem, PrintStation
from app.services.pos import audit
from app.services.pos.print_service import order_printer
from app.services.pos.common import display_name, now, parse_id
from app.services.pos.errors import PosError, not_found

# Las comandas que quedan colgadas (nadie las marcó) dejan de mostrarse después de este tiempo.
BOARD_WINDOW = timedelta(hours=12)
# Una estación con pantalla sin consultas en este tiempo se informa en la caja.
SCREEN_DOWN = timedelta(seconds=30)
# No se escribe la última consulta de la pantalla más seguido que esto.
SEEN_EVERY = timedelta(seconds=10)
ACTIVE = ('new', 'in_progress', 'ready')


# ---------------------------------------------------------------- estado

def item_state(item):
    if item.status == 'cancelled':
        return 'cancelled'
    if item.delivered_at is not None:
        return 'delivered'
    if item.prep_ready_at is not None:
        return 'ready'
    if item.prep_started_at is not None:
        return 'in_progress'
    return 'new'


def _active(ticket):
    return [item for item in ticket.items if item.status != 'cancelled']


def refresh(ticket):
    """Recalcula estado y horas de la comanda a partir de sus ítems activos."""
    items = _active(ticket)
    if not items:
        ticket.status = 'cancelled'
        return ticket
    states = [item_state(item) for item in items]
    if all(state == 'delivered' for state in states):
        ticket.status = 'delivered'
    elif all(state in ('ready', 'delivered') for state in states):
        ticket.status = 'ready'
    elif all(state == 'new' for state in states):
        ticket.status = 'new'
    else:
        ticket.status = 'in_progress'
    started = [item.prep_started_at for item in items if item.prep_started_at]
    ticket.started_at = min(started) if started else None
    ready = [item.prep_ready_at for item in items if item.prep_ready_at]
    ticket.ready_at = max(ready) if ticket.status in ('ready', 'delivered') and ready else None
    delivered = [item.delivered_at for item in items if item.delivered_at]
    ticket.delivered_at = max(delivered) if ticket.status == 'delivered' else None
    return ticket


# ---------------------------------------------------------------- desde la venta

def _screen_stations():
    return {s.id: s for s in PrintStation.query.filter_by(is_active=True, screen_enabled=True).all()}


def tickets_for_batch(sale, items, by_station):
    """Una comanda de pantalla por estación con pantalla, con los ítems recién confirmados. No hace commit.

    `by_station` agrupa los ítems por estación (lo calcula la impresión, que usa la misma regla).
    """
    stations = _screen_stations()
    tickets = []
    for station_id, group in by_station(items).items():
        if station_id not in stations:
            continue
        ticket = KitchenTicket(sale_id=sale.id, station_id=station_id, batch=group[0].batch, status='new',
                               is_practice=bool(sale.is_practice), created_at=group[0].confirmed_at or now())
        db.session.add(ticket)
        db.session.flush()
        for item in group:
            item.kitchen_ticket_id = ticket.id
        tickets.append(ticket)
    return tickets


def _tickets_of(items):
    ids = {item.kitchen_ticket_id for item in items if item.kitchen_ticket_id}
    if not ids:
        return []
    db.session.flush()
    return KitchenTicket.query.filter(KitchenTicket.id.in_(ids)).order_by(KitchenTicket.id).all()


def on_void(items):
    """Ítems anulados: la comanda los muestra tachados hasta que la cocina toca la tarjeta. No hace commit."""
    for ticket in _tickets_of(items):
        was = ticket.status
        db.session.refresh(ticket, ['items'])
        refresh(ticket)
        if was in ACTIVE:
            ticket.alert = 'void'


def on_note(item):
    """Nota agregada a un ítem ya mandado: la tarjeta la resalta. No hace commit."""
    for ticket in _tickets_of([item]):
        if ticket.status in ('new', 'in_progress'):
            ticket.alert = 'note'


# ---------------------------------------------------------------- pantalla

def _load_ticket(ticket_id):
    ticket = (KitchenTicket.query.filter_by(id=parse_id(ticket_id, 'La comanda'))
              .with_for_update().populate_existing().first())
    if ticket is None:
        raise not_found('La comanda no existe')
    return ticket


def _load_item(item_id):
    item = PosSaleItem.query.filter_by(id=parse_id(item_id, 'El ítem')).first()
    if item is None or item.kitchen_ticket_id is None:
        raise not_found('El ítem no está en ninguna comanda')
    ticket = _load_ticket(item.kitchen_ticket_id)
    db.session.refresh(item)
    return ticket, item


def _record(ticket, items, user, event_type):
    """Deja el cambio en el historial de cada venta afectada, para que la caja y el camarero se enteren."""
    by_sale = {}
    for item in items:
        by_sale.setdefault(item.sale_id, (item.sale, []))[1].append(item.id)
    for sale, item_ids in by_sale.values():
        audit.record(sale, user, event_type, ticket_id=ticket.id, station=ticket.station.name, item_ids=item_ids)


def _start(item, user, moment):
    item.prep_started_at = moment
    item.prep_started_by = user.id


def _ready(item, user, moment):
    item.prep_ready_at = moment
    item.prep_ready_by = user.id


def advance_ticket(user, ticket_id):
    """Un toque en la tarjeta: nueva → en preparación → lista. Una tarjeta con aviso solo se da por vista."""
    ticket = _load_ticket(ticket_id)
    if ticket.alert:
        ticket.alert = None
        db.session.commit()
        return ticket
    moment = now()
    items = _active(ticket)
    if ticket.status == 'new':
        for item in items:
            _start(item, user, moment)
    elif ticket.status == 'in_progress':
        changed = [item for item in items if item_state(item) in ('new', 'in_progress')]
        for item in changed:
            _ready(item, user, moment)
        refresh(ticket)
        _record(ticket, changed, user, 'kitchen_ready')
    else:
        raise PosError('La comanda ya está lista')
    refresh(ticket)
    db.session.commit()
    return ticket


def back_ticket(user, ticket_id):
    """Deshacer o recuperar: lista → en preparación → nueva."""
    ticket = _load_ticket(ticket_id)
    items = _active(ticket)
    if ticket.status == 'ready':
        changed = [item for item in items if item_state(item) == 'ready']
        for item in changed:
            item.prep_ready_at = None
            item.prep_ready_by = None
        refresh(ticket)
        _record(ticket, changed, user, 'kitchen_recalled')
    elif ticket.status == 'in_progress':
        if any(item_state(item) == 'ready' for item in items):
            for item in items:
                item.prep_ready_at = None
                item.prep_ready_by = None
        else:
            for item in items:
                item.prep_started_at = None
                item.prep_started_by = None
    else:
        raise PosError('La comanda no se puede volver atrás')
    refresh(ticket)
    db.session.commit()
    return ticket


def advance_item(user, item_id):
    """Un toque en un ítem: avanza solo ese ítem."""
    ticket, item = _load_item(item_id)
    state = item_state(item)
    moment = now()
    if state == 'new':
        _start(item, user, moment)
    elif state == 'in_progress':
        _ready(item, user, moment)
    else:
        raise PosError('El ítem ya está listo' if state in ('ready', 'delivered') else 'El ítem está anulado')
    was = ticket.status
    refresh(ticket)
    if ticket.status == 'ready' and was != 'ready':
        _record(ticket, [i for i in _active(ticket) if item_state(i) == 'ready'], user, 'kitchen_ready')
    db.session.commit()
    return ticket


def back_item(user, item_id):
    ticket, item = _load_item(item_id)
    state = item_state(item)
    was = ticket.status
    if state == 'ready':
        item.prep_ready_at = None
        item.prep_ready_by = None
    elif state == 'in_progress':
        item.prep_started_at = None
        item.prep_started_by = None
    else:
        raise PosError('El ítem no se puede volver atrás')
    refresh(ticket)
    if was == 'ready':
        _record(ticket, [item], user, 'kitchen_recalled')
    db.session.commit()
    return ticket


def ack(user, ticket_id):
    ticket = _load_ticket(ticket_id)
    ticket.alert = None
    db.session.commit()
    return ticket


# ---------------------------------------------------------------- entrega (mozo o caja)

def _deliver(items, user, moment):
    for item in items:
        item.delivered_at = moment
        item.delivered_by = user.id


def deliver_ticket(user, ticket_id):
    ticket = _load_ticket(ticket_id)
    items = [item for item in _active(ticket) if item_state(item) == 'ready']
    if not items:
        raise PosError('La comanda no tiene nada listo para entregar')
    _deliver(items, user, now())
    refresh(ticket)
    _record(ticket, items, user, 'kitchen_delivered')
    db.session.commit()
    return ticket


def deliver_sale(user, sale_id):
    """Entrega todo lo listo de la venta (de todas sus estaciones)."""
    sale_id = parse_id(sale_id, 'La venta')
    if db.session.get(PosSale, sale_id) is None:
        raise not_found('La venta no existe')
    items = (PosSaleItem.query.filter(PosSaleItem.sale_id == sale_id, PosSaleItem.status != 'cancelled',
                                      PosSaleItem.kitchen_ticket_id.isnot(None),
                                      PosSaleItem.prep_ready_at.isnot(None), PosSaleItem.delivered_at.is_(None))
             .order_by(PosSaleItem.id).all())
    if not items:
        raise PosError('No hay nada listo para entregar')
    moment = now()
    tickets = []
    for ticket_id in sorted({item.kitchen_ticket_id for item in items}):
        ticket = _load_ticket(ticket_id)
        mine = [item for item in items if item.kitchen_ticket_id == ticket.id]
        _deliver(mine, user, moment)
        refresh(ticket)
        _record(ticket, mine, user, 'kitchen_delivered')
        tickets.append(ticket)
    db.session.commit()
    return tickets


# ---------------------------------------------------------------- lecturas

def screen_stations():
    return PrintStation.query.filter_by(is_active=True, screen_enabled=True).order_by(
        PrintStation.position, PrintStation.id).all()


def _place(sale):
    if sale.table is not None:
        return sale.table.label
    if sale.channel == 'pedidosya':
        return f'PedidosYa #{sale.number}'
    return f'Mostrador #{sale.number}'


def sale_summary(sale):
    return {'id': sale.id, 'number': sale.number, 'sale_type': sale.sale_type, 'channel': sale.channel,
            'place': _place(sale), 'salon': sale.table.salon.name if sale.table is not None else None,
            'waiter': display_name(sale.waiter) if sale.waiter else None,
            'waiter_id': sale.waiter_id, 'customer_name': sale.customer_name, 'status': sale.status,
            'is_practice': sale.is_practice}


def _iso(value):
    return value.isoformat() if value is not None else None


def _qty(value):
    from app.services.pos.print_documents import _qty as qty
    return qty(value)


def item_to_dict(item):
    from app.services.pos.print_documents import _text
    return {'id': item.id, 'sale_id': item.sale_id, 'quantity': _qty(item.quantity), 'text': _text(item),
            'product_variant_id': item.product_variant_id,
            'modifiers': [m.option_name for m in item.modifiers], 'note': item.note, 'state': item_state(item),
            'cancel_reason': item.cancel_reason if item.status == 'cancelled' else None,
            'started_at': _iso(item.prep_started_at), 'ready_at': _iso(item.prep_ready_at)}


def ticket_to_dict(ticket, items=None):
    items = ticket.items if items is None else items
    sales = []
    for item in items:
        if item.sale is not None and all(s['id'] != item.sale_id for s in sales):
            sales.append(sale_summary(item.sale))
    sale = next((s for s in sales if s['id'] == ticket.sale_id), None) or (sales[0] if sales else
                                                                           sale_summary(ticket.sale))
    return {'id': ticket.id, 'station_id': ticket.station_id, 'station': ticket.station.name, 'batch': ticket.batch,
            'status': ticket.status, 'alert': ticket.alert, 'is_practice': ticket.is_practice,
            'created_at': _iso(ticket.created_at), 'started_at': _iso(ticket.started_at),
            'ready_at': _iso(ticket.ready_at), 'sale': sale, 'other_sales': [s for s in sales if s['id'] != sale['id']],
            'items': [item_to_dict(item) for item in items]}


def board(station_id, watch_only=False):
    """Comandas de la estación para la pantalla: nuevas, en preparación, listas sin entregar y las anuladas
    todavía sin ver. Registra que la pantalla está conectada, salvo en modo "solo mirar" (`watch_only`), que no
    escribe nada: sirve para ver la pantalla sin que cuente como la pantalla de la estación."""
    station = db.session.get(PrintStation, parse_id(station_id, 'La estación'))
    if station is None or not station.is_active or not station.screen_enabled:
        raise not_found('La estación no tiene pantalla activa')
    moment = now()
    if not watch_only and (station.screen_seen_at is None or moment - station.screen_seen_at > SEEN_EVERY):
        station.screen_seen_at = moment
        db.session.commit()
    since = moment - BOARD_WINDOW
    tickets = (KitchenTicket.query.filter(KitchenTicket.station_id == station.id, KitchenTicket.created_at >= since)
               .filter(db.or_(KitchenTicket.status.in_(ACTIVE), KitchenTicket.alert.isnot(None)))
               .order_by(KitchenTicket.created_at, KitchenTicket.id).all())
    return {'station': station.to_dict(), 'server_time': _iso(moment),
            'tickets': [ticket_to_dict(t) for t in tickets]}


def _prints(station):
    """La estación también imprime sus comandas: tiene la impresión activada y una impresora activa (la suya, o la de
    caja marcada como cocina, que es donde imprime una estación sin impresora propia)."""
    return bool(station.prints_orders) and order_printer(station.id) is not None


def ready_list():
    """Lo listo para retirar en todas las estaciones (para la caja y el camarero), y las estaciones que reciben
    las comandas solo por pantalla y no están consultando. Si la estación también imprime, que la pantalla no
    consulte no deja a nadie sin comandas, así que no se avisa."""
    moment = now()
    tickets = (KitchenTicket.query.filter(KitchenTicket.status == 'ready',
                                          KitchenTicket.created_at >= moment - BOARD_WINDOW)
               .order_by(KitchenTicket.ready_at, KitchenTicket.id).all())
    entries = []
    for ticket in tickets:
        ready = [item for item in _active(ticket) if item_state(item) == 'ready']
        by_sale = {}
        for item in ready:
            by_sale.setdefault(item.sale_id, []).append(item)
        for items in by_sale.values():
            data = ticket_to_dict(ticket, items)
            data['sale'] = sale_summary(items[0].sale)
            data['other_sales'] = []
            entries.append(data)
    offline = [{'id': s.id, 'name': s.name} for s in screen_stations()
               if (s.screen_seen_at is None or moment - s.screen_seen_at > SCREEN_DOWN) and not _prints(s)]
    return {'tickets': entries, 'offline_stations': offline, 'server_time': _iso(moment)}


def ready_counts(sale_ids):
    """Ítems listos sin entregar por venta (para marcar las mesas en el plano)."""
    if not sale_ids:
        return {}
    rows = (db.session.query(PosSaleItem.sale_id, db.func.count(PosSaleItem.id))
            .filter(PosSaleItem.sale_id.in_(sale_ids), PosSaleItem.status != 'cancelled',
                    PosSaleItem.prep_ready_at.isnot(None), PosSaleItem.delivered_at.is_(None))
            .group_by(PosSaleItem.sale_id).all())
    return dict(rows)
