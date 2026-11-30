"""Fábricas para los tests de ventas de Fudo en el arqueo."""
from datetime import timedelta

from app.extensions import db
from app.models.pos import CashSession
from app.services.pos.common import now


def make_session(user, register, opened_at=None, closed_at=None, practice=False, opening_float=0):
    session = CashSession(register_id=register.id, status='closed' if closed_at else 'open', is_practice=practice,
                          opened_at=opened_at or now() - timedelta(hours=2), opened_by=user.id,
                          opening_float=opening_float, closed_at=closed_at, closed_by=user.id if closed_at else None)
    db.session.add(session)
    db.session.commit()
    return session


def fudo_payload(sales):
    """sales = [(id, closed_at_utc_naive, [(method_name, amount), ...], state)] -> payload JSON:API de listSales."""
    data, included, methods = [], [], {}
    for sale_id, closed_at, payments, state in sales:
        refs = []
        for n, (method, amount) in enumerate(payments):
            if method not in methods:
                methods[method] = str(900 + len(methods))
                included.append({'type': 'PaymentMethod', 'id': methods[method], 'attributes': {'name': method}})
            payment_id = f'{sale_id}{n}'
            included.append({'type': 'Payment', 'id': payment_id, 'attributes': {'amount': amount, 'canceled': False},
                             'relationships': {'paymentMethod': {'data': {'type': 'PaymentMethod',
                                                                          'id': methods[method]}}}})
            refs.append({'type': 'Payment', 'id': payment_id})
        total = sum(amount for _method, amount in payments)
        stamp = closed_at.isoformat() + 'Z'
        data.append({'type': 'Sale', 'id': str(sale_id),
                     'attributes': {'createdAt': stamp, 'closedAt': stamp, 'total': total, 'saleType': 'DELIVERY',
                                    'saleState': state},
                     'relationships': {'payments': {'data': refs}}})
    return {'data': data, 'included': included}
