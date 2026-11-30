import os
import threading

import pytest

from app import create_app
from app.config import Config, config
from app.extensions import db
from app.models.dinner import DinnerReservation
from app.services.dinner import checkout, reservations
from app.services.dinner.errors import DinnerError
from app.services.mercadopago.fake import FakeMercadoPago
from dinner_helpers import guests_payload, make_event, slot
from test_dinner_capacity import add

PG_URL = os.getenv('POS_PG_TEST_URL')
pytestmark = pytest.mark.skipif(not PG_URL, reason='POS_PG_TEST_URL no configurada')
if PG_URL and 'test' not in PG_URL.rsplit('/', 1)[-1]:
    pytestmark = pytest.mark.skip(
        reason='POS_PG_TEST_URL tiene que apuntar a una base de test (el nombre debe contener "test")')


class PgTestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = PG_URL


@pytest.fixture
def pg_app():
    config['dinner_pg_test'] = PgTestConfig
    app = create_app('dinner_pg_test')
    with app.app_context():
        db.drop_all()
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_two_bookings_cannot_overbook_a_slot(pg_app, monkeypatch):
    FakeMercadoPago.reset()
    monkeypatch.setattr(checkout, 'client', lambda: FakeMercadoPago())
    with pg_app.app_context():
        event = make_event()
        add(event, '21:00', 5)
        body = {'name': 'Ana', 'email': 'ana@mail.com', 'phone': '1155551234', 'slot_id': slot(event, '21:00').id,
                'guests': guests_payload(event, 8)}
    barrier = threading.Barrier(2)
    results = []

    def run(n):
        with pg_app.app_context():
            barrier.wait()
            try:
                reservations.create('magnolia', {**body, 'client_request_id': f'req-{n}'})
                results.append('ok')
            except DinnerError as exc:
                results.append(exc.status)
            finally:
                db.session.remove()

    threads = [threading.Thread(target=run, args=(n,)) for n in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results, key=str) == [409, 'ok']
    with pg_app.app_context():
        assert DinnerReservation.query.filter_by(status='pendiente').count() == 1
