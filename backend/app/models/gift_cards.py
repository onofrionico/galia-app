"""Gift cards: tarjetas con código que nacen sin monto y se habilitan al venderlas, cargándoles un saldo.

El saldo no se guarda en la tarjeta: es la suma de `gift_card_movements` (carga, consumos y sus reversiones),
igual que el wallet de cafecitos. El estado (sin habilitar, con saldo, agotada, vencida, anulada) se deriva."""
from datetime import datetime

from app.extensions import db

GIFT_CARD_MOVEMENT_KINDS = ('load', 'redeem', 'redeem_reversal')


class GiftCardBatch(db.Model):
    __tablename__ = 'gift_card_batches'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    terms = db.Column(db.Text, nullable=True)
    quantity = db.Column(db.Integer, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    cards = db.relationship('GiftCard', back_populates='batch', order_by='GiftCard.id')


class GiftCard(db.Model):
    __tablename__ = 'gift_cards'

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('gift_card_batches.id'), nullable=False, index=True)
    code = db.Column(db.String(20), nullable=False, unique=True, index=True)
    # Habilitación (al venderla): quién, cuándo, cuánto se cargó y con qué medio se cobró.
    activated_at = db.Column(db.DateTime, nullable=True)
    activated_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    initial_amount = db.Column(db.Numeric(12, 2), nullable=True)
    payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=True)
    # Ingreso que dejó el cobro en la caja abierta (nulo si no había una caja abierta y no fue en efectivo).
    cash_movement_id = db.Column(db.Integer, db.ForeignKey('cash_movements.id'), nullable=True)
    expires_at = db.Column(db.Date, nullable=True)  # vale hasta el fin de ese día (hora Argentina); nulo: no vence
    note = db.Column(db.String(255), nullable=True)
    voided_at = db.Column(db.DateTime, nullable=True)
    voided_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    void_reason = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    batch = db.relationship('GiftCardBatch', back_populates='cards')
    payment_method = db.relationship('PaymentMethod')
    movements = db.relationship('GiftCardMovement', back_populates='card', order_by='GiftCardMovement.id')


class GiftCardMovement(db.Model):
    __tablename__ = 'gift_card_movements'

    id = db.Column(db.Integer, primary_key=True)
    gift_card_id = db.Column(db.Integer, db.ForeignKey('gift_cards.id'), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)  # positivo suma saldo, negativo lo consume
    pos_payment_id = db.Column(db.Integer, db.ForeignKey('pos_payments.id'), nullable=True, index=True)
    pos_sale_id = db.Column(db.Integer, db.ForeignKey('pos_sales.id'), nullable=True, index=True)
    reversal_of_id = db.Column(db.Integer, db.ForeignKey('gift_card_movements.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    card = db.relationship('GiftCard', back_populates='movements')
    sale = db.relationship('PosSale')
