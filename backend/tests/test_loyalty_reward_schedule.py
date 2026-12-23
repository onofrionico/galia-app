"""Premios por días, franja horaria y período (hora de Argentina).

El ejemplo es el de Agustin: focaccias a 4 cafecitos de lunes a jueves de 13 a 16 h, del 23/12/2026 al 1/3/2027.
Solo vive en los tests: el premio real se carga desde el admin.
"""
from datetime import date, datetime, time
from types import SimpleNamespace

import pytest

from app.extensions import db
from app.models.loyalty import LoyaltyChangeLog, LoyaltyMovement, Reward
from app.services.loyalty import pos_hooks, schedule
from app.services.loyalty.errors import LoyaltyError
from app.services.pos import sale_service
from loyalty_helpers import (auth_headers, balance_of, make_catalog, make_customer, make_reward,  # noqa: F401
                             make_user, pos_app)

ADMIN = '/api/v1/loyalty/admin'
FOCACCIA = {'weekdays': [1, 2, 3, 4], 'available_from': '13:00', 'available_until': '16:00',
            'starts_on': '2026-12-23', 'ends_on': '2027-03-01'}


def _focaccia_window(**overrides):
    fields = dict(available_weekdays='1,2,3,4', available_from=time(13), available_until=time(16),
                  starts_on=date(2026, 12, 23), ends_on=date(2027, 3, 1), name='Focaccia', cost=4)
    fields.update(overrides)
    return SimpleNamespace(weekdays=[int(d) for d in fields['available_weekdays'].split(',')]
                           if fields['available_weekdays'] else [], **fields)


def _at(monkeypatch, when):
    monkeypatch.setattr(schedule, 'now_local', lambda: when)


# --- Reglas ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('when, expected', [
    (datetime(2026, 12, 28, 13, 0), True),    # lunes, apenas abre la franja
    (datetime(2026, 12, 31, 15, 59), True),   # jueves, último minuto
    (datetime(2026, 12, 28, 16, 0), False),   # lunes a las 16: ya cerró (el fin no se incluye)
    (datetime(2026, 12, 28, 12, 59), False),  # lunes antes de las 13
    (datetime(2027, 1, 1, 14, 0), False),     # viernes
    (datetime(2027, 1, 3, 14, 0), False),     # domingo
    (datetime(2026, 12, 22, 14, 0), False),   # martes antes de que empiece el período
    (datetime(2027, 3, 1, 14, 0), True),      # lunes 1/3: el último día se incluye
    (datetime(2027, 3, 2, 14, 0), False),     # martes 2/3: ya terminó
])
def test_focaccia_window(when, expected):
    assert schedule.is_available(_focaccia_window(), when) is expected


def test_reward_without_schedule_is_always_available():
    plain = SimpleNamespace(weekdays=[], available_from=None, available_until=None, starts_on=None, ends_on=None)
    assert schedule.is_available(plain, datetime(2027, 1, 3, 3, 0))
    assert schedule.label(plain) is None


def test_labels():
    assert schedule.label(_focaccia_window(), date(2026, 12, 23)) == 'lun a jue · de 13 a 16 h · hasta 1/3/2027'
    assert schedule.label(_focaccia_window(), date(2026, 12, 1)) == \
        'lun a jue · de 13 a 16 h · desde 23/12/2026 · hasta 1/3/2027'
    other = _focaccia_window(available_weekdays='1,3,5', available_from=time(9, 30), available_until=time(11),
                             starts_on=None, ends_on=None)
    assert schedule.label(other) == 'lun, mié y vie · de 9:30 a 11 h'
    assert schedule.label(_focaccia_window(available_weekdays='6', available_from=None, available_until=None,
                                           starts_on=None, ends_on=None)) == 'sáb'


def test_unavailable_messages():
    with pytest.raises(LoyaltyError) as exc:
        schedule.require_available(_focaccia_window(), datetime(2027, 1, 1, 14, 0))
    assert exc.value.message == 'Focaccia se canjea solo lun a jue · de 13 a 16 h · hasta 1/3/2027'
    with pytest.raises(LoyaltyError) as exc:
        schedule.require_available(_focaccia_window(), datetime(2026, 12, 21, 14, 0))
    assert exc.value.message == 'Focaccia se canjea solo lun a jue · de 13 a 16 h · desde 23/12/2026 · hasta 1/3/2027'
    with pytest.raises(LoyaltyError) as exc:
        schedule.require_available(_focaccia_window(), datetime(2027, 3, 2, 14, 0))
    assert exc.value.message == 'El premio Focaccia terminó el 1/3/2027'


# --- Canje en la caja -----------------------------------------------------------------------------------------

def _focaccia_reward(cat):
    reward = make_reward(cat.unidad, 4, name='Focaccia')
    reward.available_weekdays = '1,2,3,4'
    reward.available_from, reward.available_until = time(13), time(16)
    reward.starts_on, reward.ends_on = date(2026, 12, 23), date(2027, 3, 1)
    db.session.commit()
    return reward


def _sale_with_customer(cashier, customer, cafecitos):
    db.session.add(LoyaltyMovement(customer_id=customer.id, kind='adjustment', amount=cafecitos, reason='seed'))
    db.session.commit()
    sale = sale_service.open_sale(cashier, 'counter')
    pos_hooks.set_customer(cashier, sale.id, customer.id)
    return sale


def test_redeem_inside_window(pos_app, monkeypatch):
    cashier = make_user('caja@test.com', modules=('POS',))
    cat = make_catalog()
    reward = _focaccia_reward(cat)
    customer = make_customer()
    sale = _sale_with_customer(cashier, customer, 4)
    _at(monkeypatch, datetime(2026, 12, 29, 14, 30))  # martes
    pos_hooks.add_redemption(cashier, sale.id, reward.id, None)
    assert balance_of(customer) == 0


def test_redeem_outside_window_is_rejected_and_nothing_is_spent(pos_app, monkeypatch):
    cashier = make_user('caja@test.com', modules=('POS',))
    cat = make_catalog()
    reward = _focaccia_reward(cat)
    customer = make_customer()
    sale = _sale_with_customer(cashier, customer, 4)
    _at(monkeypatch, datetime(2027, 1, 1, 14, 30))  # viernes
    with pytest.raises(LoyaltyError, match='se canjea solo lun a jue'):
        pos_hooks.add_redemption(cashier, sale.id, reward.id, None)
    db.session.rollback()
    assert balance_of(customer) == 4
    assert LoyaltyMovement.query.filter_by(kind='redeem').count() == 0


def test_pos_and_public_lists(pos_app, monkeypatch):
    client = pos_app.test_client()
    cashier = make_user('caja@test.com', modules=('POS',))
    headers = auth_headers(client, cashier)
    cat = make_catalog()
    make_reward(cat.taza, 8, name='Café gratis')
    _focaccia_reward(cat)
    ended = make_reward(cat.unidad, 2, name='Promo vieja')
    ended.ends_on = date(2026, 12, 1)
    db.session.commit()

    _at(monkeypatch, datetime(2027, 1, 1, 14, 30))  # viernes: la focaccia se ve pero no se canjea
    pos = client.get('/api/v1/loyalty/rewards', headers=headers).get_json()
    assert [(r['name'], r['available_now'], r['schedule']) for r in pos] == [
        ('Focaccia', False, 'lun a jue · de 13 a 16 h · hasta 1/3/2027'), ('Café gratis', True, None)]
    public = client.get('/api/public/loyalty/rewards').get_json()
    assert public == [
        {'name': 'Focaccia', 'cost': 4, 'schedule': 'lun a jue · de 13 a 16 h · hasta 1/3/2027', 'available_now': False},
        {'name': 'Café gratis', 'cost': 8, 'schedule': None, 'available_now': True}]

    _at(monkeypatch, datetime(2027, 3, 2, 14, 0))  # terminó el período: ya no se muestra
    names = [r['name'] for r in client.get('/api/public/loyalty/rewards').get_json()]
    assert names == ['Café gratis']


# --- Configuración en el admin ---------------------------------------------------------------------------------

def _admin(pos_app):
    client = pos_app.test_client()
    manager = make_user('fide@test.com', modules=('Fidelizacion',))
    return client, auth_headers(client, manager)


def test_admin_creates_focaccia_reward_with_window(pos_app):
    client, headers = _admin(pos_app)
    cat = make_catalog()
    resp = client.post(f'{ADMIN}/rewards', headers=headers,
                       json={'name': 'Focaccia', 'cost': 4, 'variant_ids': [cat.unidad.id], **FOCACCIA})
    assert resp.status_code == 201
    body = resp.get_json()
    assert {k: body[k] for k in FOCACCIA} == FOCACCIA
    reward = db.session.get(Reward, body['id'])
    assert reward.available_weekdays == '1,2,3,4' and reward.available_from == time(13)


def test_admin_updates_and_clears_window_with_log(pos_app):
    client, headers = _admin(pos_app)
    cat = make_catalog()
    reward = make_reward(cat.unidad, 4, name='Focaccia')
    resp = client.put(f'{ADMIN}/rewards/{reward.id}', headers=headers, json=FOCACCIA)
    assert resp.status_code == 200
    logs = {(l.field, l.old_value, l.new_value) for l in LoyaltyChangeLog.query.filter_by(entity='reward')}
    assert ('available_weekdays', None, '1,2,3,4') in logs
    assert ('available_from', None, '13:00:00') in logs and ('ends_on', None, '2027-03-01') in logs

    cleared = client.put(f'{ADMIN}/rewards/{reward.id}', headers=headers,
                         json={'weekdays': [], 'available_from': None, 'available_until': None,
                               'starts_on': None, 'ends_on': None}).get_json()
    assert cleared['weekdays'] == [] and cleared['schedule'] is None and cleared['available_now'] is True
    # Los siete días es lo mismo que ninguno.
    every_day = client.put(f'{ADMIN}/rewards/{reward.id}', headers=headers, json={'weekdays': [1, 2, 3, 4, 5, 6, 7]})
    assert every_day.get_json()['weekdays'] == []


@pytest.mark.parametrize('body, message', [
    ({'available_from': '13:00'}, 'Cargá el horario de inicio y el de fin'),
    ({'available_from': '16:00', 'available_until': '13:00'}, 'El horario de fin tiene que ser después'),
    ({'starts_on': '2027-03-01', 'ends_on': '2026-12-23'}, 'La fecha de fin no puede ser anterior'),
    ({'weekdays': [0, 8]}, 'del 1 (lunes) al 7 (domingo)'),
    ({'weekdays': 'lunes'}, 'Los días tienen que ser una lista'),
    ({'available_from': '25:00', 'available_until': '26:00'}, 'tiene que ser una hora'),
    ({'ends_on': '1/3/2027'}, 'tiene que ser una fecha'),
])
def test_admin_rejects_invalid_windows(pos_app, body, message):
    client, headers = _admin(pos_app)
    cat = make_catalog()
    reward = make_reward(cat.unidad, 4, name='Focaccia')
    resp = client.put(f'{ADMIN}/rewards/{reward.id}', headers=headers, json=body)
    assert resp.status_code == 400 and message in resp.get_json()['error']


def test_partial_update_validates_against_saved_values(pos_app):
    client, headers = _admin(pos_app)
    cat = make_catalog()
    reward = make_reward(cat.unidad, 4, name='Focaccia')
    client.put(f'{ADMIN}/rewards/{reward.id}', headers=headers, json=FOCACCIA)
    # Solo se cambia el inicio, y queda después del fin que ya estaba guardado.
    resp = client.put(f'{ADMIN}/rewards/{reward.id}', headers=headers, json={'available_from': '17:00'})
    assert resp.status_code == 400
