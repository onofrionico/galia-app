"""Fábricas compartidas por los tests de la cena Magnolia."""
from datetime import date
from decimal import Decimal

from app.extensions import db
from app.models.dinner import DinnerEvent, DinnerOption, DinnerSlot
from app.models.pos import PaymentMethod
from pos_helpers import auth_headers, make_catalog, make_floor, make_user, pos_app  # noqa: F401

SLOT_LABELS = ('20:30', '21:00', '21:30', '22:00')


def make_event(capacity=50, slot_capacity=15, menu_price='55000', pairing_price='15000', with_options=True,
               reservations_open=True, kids_menu_price=None, slug='magnolia', event_date=date(2026, 12, 11),
               series='magnolia'):
    """La cena con sus 4 horarios y, si `with_options`, 2 entradas y 2 principales activas."""
    method = PaymentMethod.query.filter_by(name='Seña online (Mercado Pago)').first()
    if method is None:  # una sola vez aunque se creen varias ediciones
        method = PaymentMethod(name='Seña online (Mercado Pago)', kind='other', is_active=False,
                               invoiced_externally=True, is_mercadopago=False, position=99)
        db.session.add(method)
        db.session.flush()
    event = DinnerEvent(slug=slug, series=series, name='Magnolia Cocina × Galia', event_date=event_date,
                        includes=['Bebida', 'Postre (se elige en la cena)', 'Café', 'Agua libre'],
                        menu_price=Decimal(menu_price), pairing_price=Decimal(pairing_price), deposit_percent=50,
                        kids_menu_price=Decimal(kids_menu_price) if kids_menu_price is not None else None,
                        total_capacity=capacity, hold_minutes=15, reservations_open=reservations_open,
                        deposit_payment_method_id=method.id)
    db.session.add(event)
    db.session.flush()
    for position, label in enumerate(SLOT_LABELS):
        db.session.add(DinnerSlot(event_id=event.id, label=label, capacity=slot_capacity, position=position))
    if with_options:
        for course in ('entrada', 'principal'):
            for n in (1, 2):
                db.session.add(DinnerOption(event_id=event.id, course=course, name=f'{course.title()} {n}',
                                            position=n, is_active=True))
    if kids_menu_price is not None:
        for n, name in enumerate(('Milanesa con papas', 'Fideos con manteca'), start=1):
            db.session.add(DinnerOption(event_id=event.id, course='infantil', name=name, position=n, is_active=True))
    db.session.commit()
    return event


def option_ids(event, course):
    return [o.id for o in event.options if o.course == course and o.is_active]


def guests_payload(event, n, pairing=0, **extra):
    """`n` comensales con la primera entrada y el primer principal; los primeros `pairing` con maridaje."""
    starter = option_ids(event, 'entrada')[0]
    main = option_ids(event, 'principal')[0]
    return [{'starter_option_id': starter, 'main_option_id': main, 'pairing': i < pairing,
             'gluten_free': False, 'vegetarian': False, 'allergies': None, **extra} for i in range(n)]


def kid_payload(event, **extra):
    """Un comensal de menú infantil con el primer plato infantil."""
    return {'is_child': True, 'main_option_id': option_ids(event, 'infantil')[0], 'pairing': False,
            'gluten_free': False, 'vegetarian': False, 'allergies': None, **extra}


def slot(event, label):
    return next(s for s in event.slots if s.label == label)


import pytest  # noqa: E402

from app.services.mercadopago.fake import FakeMercadoPago  # noqa: E402
from mp_helpers import configure_mp  # noqa: E402


@pytest.fixture
def fake_mp(pos_app, monkeypatch):
    """MercadoPago de mentira configurado, y las URLs públicas de la carta y del backend."""
    monkeypatch.setenv('MP_FAKE', '1')
    monkeypatch.setenv('CARTA_SITE_URL', 'https://carta.test')
    monkeypatch.setenv('BACKEND_PUBLIC_URL', 'https://api.test')
    FakeMercadoPago.reset()
    configure_mp()
    yield FakeMercadoPago
    FakeMercadoPago.reset()
