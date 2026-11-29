"""Ventas de Fudo en el arqueo: detalle de pagos de cada venta y mapeo de medios de Fudo a medios de Galia."""
from datetime import datetime

from app.extensions import db


class SalePayment(db.Model):
    """Un pago (no cancelado) de una venta importada de Fudo. Lo que entra a la caja es la suma de estos montos."""
    __tablename__ = 'sale_payments'

    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey('sales.id', ondelete='CASCADE'), nullable=False, index=True)
    method_name = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    # Medio de Galia al que se sumó en el arqueo, congelado al cerrar la caja (None = informativo o caja abierta).
    payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=True)

    sale = db.relationship('Sale', back_populates='payments')


class FudoPaymentMethodMap(db.Model):
    """A qué medio de Galia se suma un medio de pago de Fudo en el arqueo. Sin medio = solo informativo."""
    __tablename__ = 'fudo_payment_method_maps'

    id = db.Column(db.Integer, primary_key=True)
    fudo_name = db.Column(db.String(100), nullable=False, unique=True)
    payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=True)
    updated_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    payment_method = db.relationship('PaymentMethod')


class FudoPaymentMethodMapEvent(db.Model):
    """Historial de cambios del mapeo (y de la caja que recibe las ventas de Fudo, con fudo_name '__register__')."""
    __tablename__ = 'fudo_payment_method_map_events'

    id = db.Column(db.Integer, primary_key=True)
    fudo_name = db.Column(db.String(100), nullable=False)
    old_value = db.Column(db.Integer, nullable=True)
    new_value = db.Column(db.Integer, nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    user = db.relationship('User')
