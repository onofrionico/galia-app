from app.extensions import db

PAYMENT_KINDS = ('cash', 'card', 'transfer', 'other')


class PaymentMethod(db.Model):
    __tablename__ = 'payment_methods'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)
    kind = db.Column(db.String(20), nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    # Si este medio ya lo factura otro sistema (MercadoPago, terminal): Galia no lo incluye en sus facturas.
    invoiced_externally = db.Column(db.Boolean, nullable=False,
                                    default=lambda ctx: ctx.get_current_parameters().get('kind') != 'cash')
    # Los pagos de este medio entran a la cuenta de MercadoPago (se concilian).
    is_mercadopago = db.Column(db.Boolean, nullable=False, default=False)
    # Razón social que factura los pagos de este medio. Vacío: la predeterminada.
    fiscal_emitter_id = db.Column(db.Integer, db.ForeignKey('fiscal_settings.id'), nullable=True)
    # Medio con el que se paga usando el saldo de una gift card. Solo se cobra por el canje de gift cards (no es
    # plata que entra a una caja), así que no se ofrece como un medio más ni se cuenta en el cierre.
    is_gift_card = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'kind': self.kind, 'position': self.position,
                'is_active': self.is_active, 'invoiced_externally': self.invoiced_externally,
                'is_mercadopago': self.is_mercadopago, 'fiscal_emitter_id': self.fiscal_emitter_id,
                'is_gift_card': bool(self.is_gift_card)}


class PosPayment(db.Model):
    __tablename__ = 'pos_payments'

    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey('pos_sales.id'), nullable=False, index=True)
    payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=False)
    method_name = db.Column(db.String(50), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    tendered = db.Column(db.Numeric(12, 2), nullable=True)
    change = db.Column(db.Numeric(12, 2), nullable=True)
    client_request_id = db.Column(db.String(64), nullable=True, unique=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)
    cancelled_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    cancel_reason = db.Column(db.String(255), nullable=True)
    cancel_reason_id = db.Column(db.Integer, db.ForeignKey('cancel_reasons.id'), nullable=True)
    # Sesión de caja abierta al registrar el pago y al anularlo (nulas: sin caja).
    cash_session_id = db.Column(db.Integer, db.ForeignKey('cash_sessions.id'), nullable=True, index=True)
    cancel_cash_session_id = db.Column(db.Integer, db.ForeignKey('cash_sessions.id'), nullable=True, index=True)
    # Id del pago en MercadoPago (cobros del Point o asociados en la conciliación).
    mp_payment_id = db.Column(db.String(80), nullable=True, index=True)

    sale = db.relationship('PosSale', back_populates='payments')

    @property
    def is_active(self):
        return self.cancelled_at is None
