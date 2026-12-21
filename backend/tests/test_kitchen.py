"""Pantalla de cocina: comandas por estación, estados, avisos y entrega."""
import pytest

from app.extensions import db
from app.models.pos import KitchenTicket, PosSaleEvent, Printer, PrintJob
from app.services.kitchen import service as kitchen
from app.services.pos import sale_service
from app.services.pos.errors import PosError
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401
from print_helpers import make_kitchen_product, make_printer, make_station


@pytest.fixture
def ctx(pos_app):
    user = make_user('caja@test.com', modules=('POS', 'Anular', 'Camarero'))
    cook = make_user('cocina@test.com', modules=('Cocina',))
    cat = make_catalog()
    food = make_kitchen_product()
    _salon, t1, _t2 = make_floor()
    cocina, barra = make_station('Cocina'), make_station('Barra')
    cocina.screen_enabled = True
    cocina.prints_orders = False
    food.category.station_id = cocina.id
    cat.category.station_id = barra.id
    db.session.commit()
    make_printer('Térmica cocina', station=cocina)
    make_printer('Térmica barra', station=barra)
    return user, cook, cat, food, t1, cocina, barra


def _order(user, food, cat, table, qty=2):
    sale = sale_service.open_sale(user, 'salon', table_id=table.id, people=2)
    sale_service.add_item(user, sale.id, food.variant.id, quantity=qty, note='sin sal')
    sale_service.add_item(user, sale.id, cat.unidad.id)
    sale_service.confirm_batch(user, sale.id)
    return sale


def _ticket():
    return KitchenTicket.query.one()


def test_batch_creates_screen_ticket_and_skips_printer(ctx):
    user, _cook, cat, food, t1, cocina, barra = ctx
    sale = _order(user, food, cat, t1)
    ticket = _ticket()
    assert (ticket.sale_id, ticket.station_id, ticket.batch, ticket.status) == (sale.id, cocina.id, 1, 'new')
    assert [i.product_name for i in ticket.items] == ['Tostado']
    # Cocina va solo por pantalla; Barra sigue imprimiendo.
    assert [j.station_id for j in PrintJob.query.filter_by(kind='order')] == [barra.id]


def test_both_printer_and_screen(ctx):
    user, _cook, cat, food, t1, cocina, _barra = ctx
    cocina.prints_orders = True
    db.session.commit()
    _order(user, food, cat, t1)
    assert KitchenTicket.query.count() == 1
    assert PrintJob.query.filter_by(kind='order', station_id=cocina.id).count() == 1


def test_screen_disabled_creates_nothing(ctx):
    user, _cook, cat, food, t1, cocina, _barra = ctx
    cocina.screen_enabled = False
    db.session.commit()
    _order(user, food, cat, t1)
    assert KitchenTicket.query.count() == 0


def test_two_taps_start_then_ready(ctx):
    user, cook, cat, food, t1, _cocina, _barra = ctx
    sale = _order(user, food, cat, t1)
    ticket = kitchen.advance_ticket(cook, _ticket().id)
    assert ticket.status == 'in_progress' and ticket.started_at is not None and ticket.ready_at is None
    item = ticket.items[0]
    assert item.prep_started_by == cook.id
    ticket = kitchen.advance_ticket(cook, ticket.id)
    assert ticket.status == 'ready' and ticket.ready_at is not None
    assert PosSaleEvent.query.filter_by(sale_id=sale.id, event_type='kitchen_ready').count() == 1
    with pytest.raises(PosError):
        kitchen.advance_ticket(cook, ticket.id)


def test_back_undoes_each_step(ctx):
    user, cook, cat, food, t1, _cocina, _barra = ctx
    _order(user, food, cat, t1)
    ticket_id = _ticket().id
    kitchen.advance_ticket(cook, ticket_id)
    kitchen.advance_ticket(cook, ticket_id)
    ticket = kitchen.back_ticket(cook, ticket_id)
    assert ticket.status == 'in_progress' and ticket.items[0].prep_ready_at is None
    ticket = kitchen.back_ticket(cook, ticket_id)
    assert ticket.status == 'new' and ticket.items[0].prep_started_at is None
    with pytest.raises(PosError):
        kitchen.back_ticket(cook, ticket_id)


def test_items_advance_one_by_one(ctx):
    user, cook, cat, food, t1, _cocina, _barra = ctx
    sale = sale_service.open_sale(user, 'salon', table_id=t1.id, people=2)
    sale_service.add_item(user, sale.id, food.variant.id, note='a')
    sale_service.add_item(user, sale.id, food.variant.id, note='b')
    sale_service.confirm_batch(user, sale.id)
    first, second = _ticket().items
    assert kitchen.advance_item(cook, first.id).status == 'in_progress'
    kitchen.advance_item(cook, first.id)
    ticket = kitchen.advance_item(cook, second.id)
    assert ticket.status == 'in_progress'
    ticket = kitchen.advance_item(cook, second.id)
    assert ticket.status == 'ready'
    assert ticket.started_at == first.prep_started_at


def test_void_marks_alert_and_tap_only_acknowledges(ctx):
    user, cook, cat, food, t1, _cocina, _barra = ctx
    sale = _order(user, food, cat, t1)
    item = _ticket().items[0]
    sale_service.cancel_item(user, sale.id, item.id, 'Se equivocó')
    ticket = _ticket()
    assert ticket.status == 'cancelled' and ticket.alert == 'void'
    board = kitchen.board(ticket.station_id)
    assert [t['id'] for t in board['tickets']] == [ticket.id]
    assert board['tickets'][0]['items'][0]['state'] == 'cancelled'
    ticket = kitchen.advance_ticket(cook, ticket.id)
    assert ticket.alert is None and ticket.status == 'cancelled'
    assert kitchen.board(ticket.station_id)['tickets'] == []


def test_note_on_sent_item_alerts(ctx):
    user, cook, cat, food, t1, _cocina, _barra = ctx
    sale = _order(user, food, cat, t1)
    item = _ticket().items[0]
    sale_service.set_item_note(user, sale.id, item.id, 'bien tostado')
    assert _ticket().alert == 'note'


def test_waiter_delivers_ready_items(ctx):
    user, cook, cat, food, t1, _cocina, _barra = ctx
    sale = _order(user, food, cat, t1)
    ticket_id = _ticket().id
    with pytest.raises(PosError):
        kitchen.deliver_sale(user, sale.id)
    kitchen.advance_ticket(cook, ticket_id)
    kitchen.advance_ticket(cook, ticket_id)
    ready = kitchen.ready_list()['tickets']
    assert [(t['id'], t['sale']['place']) for t in ready] == [(ticket_id, 'Mesa 1')]
    assert kitchen.ready_counts([sale.id]) == {sale.id: 1}
    tickets = kitchen.deliver_sale(user, sale.id)
    assert [t.status for t in tickets] == ['delivered']
    assert tickets[0].items[0].delivered_by == user.id
    assert kitchen.ready_list()['tickets'] == []
    assert kitchen.board(tickets[0].station_id)['tickets'] == []


def test_split_keeps_kitchen_state(ctx):
    user, cook, cat, food, t1, _cocina, _barra = ctx
    sale = _order(user, food, cat, t1, qty=2)
    ticket_id = _ticket().id
    kitchen.advance_ticket(cook, ticket_id)
    kitchen.advance_ticket(cook, ticket_id)
    item = _ticket().items[0]
    sale_service.split_sale(user, sale.id, [{'item_id': item.id, 'quantity': 1}])
    ticket = _ticket()
    assert len(ticket.items) == 2 and all(i.prep_ready_at is not None for i in ticket.items)
    entries = kitchen.ready_list()['tickets']
    assert len(entries) == 2 and len({e['sale']['id'] for e in entries}) == 2


def test_practice_ticket_is_marked(ctx):
    user, _cook, cat, food, t1, _cocina, _barra = ctx
    sale = sale_service.open_sale(user, 'salon', table_id=t1.id, people=1)
    sale.is_practice = True
    db.session.commit()
    sale_service.add_item(user, sale.id, food.variant.id)
    sale_service.confirm_batch(user, sale.id)
    assert _ticket().is_practice is True


def test_api_permissions_and_flow(ctx, pos_app):
    user, cook, cat, food, t1, cocina, _barra = ctx
    client = pos_app.test_client()
    cook_h, waiter_h = auth_headers(client, cook), auth_headers(client, user)
    sale = _order(user, food, cat, t1)
    assert client.get(f'/api/v1/kitchen/stations/{cocina.id}/board', headers=waiter_h).status_code == 403
    response = client.get('/api/v1/kitchen/stations', headers=cook_h)
    assert [s['name'] for s in response.get_json()['stations']] == ['Cocina']
    board = client.get(f'/api/v1/kitchen/stations/{cocina.id}/board', headers=cook_h).get_json()
    ticket = board['tickets'][0]
    assert ticket['sale']['place'] == 'Mesa 1' and ticket['items'][0]['note'] == 'sin sal'
    assert ticket['items'][0]['quantity'] == '2'
    for _ in range(2):
        assert client.post(f"/api/v1/kitchen/tickets/{ticket['id']}/advance", headers=cook_h).status_code == 200
    assert client.post(f"/api/v1/kitchen/tickets/{ticket['id']}/deliver", headers=cook_h).status_code == 403
    floor = client.get('/api/v1/pos/floor', headers=waiter_h).get_json()
    counts = [s['kitchen_ready_count'] for t in floor['tables'] for s in t['sales']]
    assert counts == [1]
    sale_json = client.get(f'/api/v1/pos/sales/{sale.id}', headers=waiter_h).get_json()
    assert [i['kitchen_state'] for i in sale_json['items']] == ['ready', None]
    response = client.post(f'/api/v1/kitchen/sales/{sale.id}/deliver', headers=waiter_h)
    assert response.status_code == 200 and response.get_json()['tickets'][0]['status'] == 'delivered'


def test_offline_screen_is_reported(ctx):
    _user, _cook, _cat, _food, _t1, cocina, _barra = ctx
    assert [s['name'] for s in kitchen.ready_list()['offline_stations']] == ['Cocina']
    kitchen.board(cocina.id)
    assert kitchen.ready_list()['offline_stations'] == []


def test_station_config_validates_thresholds(ctx, pos_app):
    _user, _cook, _cat, _food, _t1, cocina, _barra = ctx
    admin = make_user('admin@test.com', role='admin')
    client = pos_app.test_client()
    headers = auth_headers(client, admin)
    url = f'/api/v1/pos/config/print-stations/{cocina.id}'
    response = client.put(url, json={'warn_after_minutes': 10, 'late_after_minutes': 5}, headers=headers)
    assert response.status_code == 400
    response = client.put(url, json={'screen_enabled': True, 'prints_orders': True, 'warn_after_minutes': 5,
                                     'late_after_minutes': 10}, headers=headers)
    data = response.get_json()
    assert response.status_code == 200 and data['prints_orders'] and data['late_after_minutes'] == 10


def test_watch_only_board_does_not_count_as_connected(ctx):
    user, _cook, cat, food, t1, cocina, _barra = ctx
    _order(user, food, cat, t1)
    board = kitchen.board(cocina.id, watch_only=True)
    assert [t['status'] for t in board['tickets']] == ['new']
    assert db.session.get(type(cocina), cocina.id).screen_seen_at is None
    assert [s['name'] for s in kitchen.ready_list()['offline_stations']] == ['Cocina']


def test_station_that_also_prints_is_not_reported_offline(ctx):
    _user, _cook, _cat, _food, _t1, cocina, _barra = ctx
    cocina.prints_orders = True
    db.session.commit()
    assert kitchen.ready_list()['offline_stations'] == []


def test_station_printing_on_cashier_kitchen_printer_is_not_reported_offline(ctx):
    _user, _cook, _cat, _food, _t1, cocina, _barra = ctx
    for printer in Printer.query.filter_by(station_id=cocina.id):
        printer.is_active = False
    cocina.prints_orders = True
    db.session.commit()
    assert [s['name'] for s in kitchen.ready_list()['offline_stations']] == ['Cocina']
    caja = make_printer('Térmica caja', cashier=True)
    caja.is_kitchen = True
    db.session.commit()
    assert kitchen.ready_list()['offline_stations'] == []


def test_api_watch_only_reads_without_writing(ctx, pos_app):
    user, cook, cat, food, t1, cocina, _barra = ctx
    client = pos_app.test_client()
    cook_h = auth_headers(client, cook)
    _order(user, food, cat, t1)
    url = f'/api/v1/kitchen/stations/{cocina.id}/board?solo_mirar=1'
    response = client.get(url, headers=cook_h)
    assert response.status_code == 200
    assert [t['status'] for t in response.get_json()['tickets']] == ['new']
    db.session.expire_all()
    assert db.session.get(type(cocina), cocina.id).screen_seen_at is None
    assert _ticket().status == 'new' and _ticket().items[0].prep_started_at is None
