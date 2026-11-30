from datetime import datetime
from decimal import Decimal

from app.extensions import db
from app.models.dinner import DinnerReservation
from app.services.dinner import checkout
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import fake_mp, make_event, pos_app, slot  # noqa: F401


def _reservation(event, hold=datetime(2026, 12, 1, 15, 15)):
    reservation = DinnerReservation(event_id=event.id, slot_id=slot(event, '21:00').id, code='MAG-ABC234',
                                    name='Ana Pérez', email='ana@mail.com', phone='+5491155551234', guests_count=2,
                                    total=Decimal('125000'), deposit=Decimal('62500'), status='pendiente',
                                    hold_expires_at=hold)
    db.session.add(reservation)
    db.session.commit()
    return reservation


def test_preference_body_amount_and_reference(fake_mp):
    event = make_event()
    body = checkout.preference_body(_reservation(event), event)
    item = body['items'][0]
    assert item['unit_price'] == 62500.0
    assert item['quantity'] == 1
    assert item['currency_id'] == 'ARS'
    assert body['external_reference'] == 'MAG-ABC234'
    assert body['notification_url'] == 'https://api.test/api/public/dinner/mp-notify'
    assert body['back_urls']['success'] == 'https://carta.test/magnolia?reserva=MAG-ABC234'
    assert body['payer']['email'] == 'ana@mail.com'


def test_preference_expiration_matches_hold_in_argentina_time(fake_mp):
    event = make_event()
    body = checkout.preference_body(_reservation(event), event)
    assert body['expires'] is True
    assert body['expiration_date_to'] == '2026-12-01T12:15:00.000-03:00'


def test_fake_preference_and_payment_roundtrip(fake_mp):
    event = make_event()
    reservation = _reservation(event)
    pref_id, init_point = checkout.create_preference(reservation, event)
    assert init_point.startswith('https://carta.test/magnolia?reserva=MAG-ABC234')
    payment = FakeMercadoPago.pay_preference(pref_id)
    found = checkout.client().search_payments_by_reference('MAG-ABC234')
    assert found[0]['status'] == 'approved'
    assert checkout.client().get_payment(payment['id'])['transaction_amount'] == 62500.0
