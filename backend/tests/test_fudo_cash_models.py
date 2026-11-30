"""Modelos de ventas de Fudo en el arqueo: pagos de la venta y mapeo de medios."""
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import FudoPaymentMethodMap, Sale, SalePayment
from pos_helpers import pos_app  # noqa: F401


def _fudo_sale(external_id=1):
    sale = Sale(external_id=external_id, fecha=date(2026, 11, 29), creacion=datetime(2026, 11, 29, 15),
                cerrada=datetime(2026, 11, 29, 15, 30), estado='Cerrada', total=1000, source='fudo')
    db.session.add(sale)
    db.session.flush()
    return sale


def test_sale_payments_cascade(pos_app):
    sale = _fudo_sale()
    sale.payments.append(SalePayment(method_name='Efectivo Pedidos Ya', amount=Decimal('1000')))
    db.session.commit()
    assert SalePayment.query.count() == 1
    db.session.delete(sale)
    db.session.commit()
    assert SalePayment.query.count() == 0


def test_map_fudo_name_unique(pos_app):
    db.session.add(FudoPaymentMethodMap(fudo_name='Online Pedidos Ya'))
    db.session.commit()
    db.session.add(FudoPaymentMethodMap(fudo_name='Online Pedidos Ya'))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
