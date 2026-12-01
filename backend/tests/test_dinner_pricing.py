from decimal import Decimal

from app.services.dinner import pricing
from dinner_helpers import make_event, pos_app  # noqa: F401


def test_totals_two_guests_one_pairing(pos_app):
    event = make_event()
    guests = [{'pairing': True}, {'pairing': False}]
    assert pricing.totals(event, guests) == (Decimal('125000'), Decimal('62500'))


def test_deposit_rounds_up_to_peso(pos_app):
    event = make_event(menu_price='55001')
    assert pricing.totals(event, [{'pairing': False}]) == (Decimal('55001'), Decimal('27501'))


def test_totals_with_child(pos_app):
    event = make_event(kids_menu_price='25000')
    guests = [{'pairing': True}, {'pairing': False, 'is_child': True}]
    assert pricing.totals(event, guests) == (Decimal('95000'), Decimal('47500'))
