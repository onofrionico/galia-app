"""PedidosYa: configuración de la integración, mapeo de productos y registro de los avisos que llegan."""
from app.extensions import db

SETTINGS_ID = 1
EVENT_KINDS = ('order', 'status')


class PedidosYaSettings(db.Model):
    """Una sola fila. El secreto con el que PedidosYa firma sus avisos va cifrado."""
    __tablename__ = 'pedidosya_settings'

    id = db.Column(db.Integer, primary_key=True)
    # Interruptor: apagado, los avisos se guardan pero no crean ventas.
    enabled = db.Column(db.Boolean, nullable=False, default=False)
    # Código del local en PedidosYa (remoteId / código POS del vendor). Viene en la URL de cada aviso.
    remote_id = db.Column(db.String(80), nullable=True)
    webhook_secret = db.Column(db.Text, nullable=True)
    # Credencial de agregador para llamar a la Middleware API (login). La contraseña va cifrada.
    middleware_username = db.Column(db.String(120), nullable=True)
    middleware_password = db.Column(db.Text, nullable=True)
    # Par de claves PGP con el que PedidosYa nos cifra la credencial. La privada va cifrada y nunca sale del backend.
    pgp_public_key = db.Column(db.Text, nullable=True)
    pgp_private_key = db.Column(db.Text, nullable=True)
    pgp_created_at = db.Column(db.DateTime, nullable=True)
    # Usuario a nombre del que entran los pedidos (auditoría, created_by).
    operator_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    online_payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=True)
    cash_payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=True)
    updated_at = db.Column(db.DateTime, nullable=True)


class PedidosYaProductMap(db.Model):
    """Producto de PedidosYa (su remoteCode, o el nombre si no tiene) → variante de Galia."""
    __tablename__ = 'pedidosya_product_maps'

    id = db.Column(db.Integer, primary_key=True)
    pedidosya_code = db.Column(db.String(120), nullable=False, unique=True)
    pedidosya_name = db.Column(db.String(200), nullable=True)
    product_variant_id = db.Column(db.Integer, db.ForeignKey('product_variants.id'), nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False)

    variant = db.relationship('ProductVariant')


class PedidosYaEvent(db.Model):
    """Cada aviso de PedidosYa, crudo, para auditar y reprocesar."""
    __tablename__ = 'pedidosya_events'

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(10), nullable=False)
    order_token = db.Column(db.String(80), nullable=True, index=True)
    status = db.Column(db.String(40), nullable=True)
    payload = db.Column(db.JSON, nullable=False)
    received_at = db.Column(db.DateTime, nullable=False)
    processed_at = db.Column(db.DateTime, nullable=True)
    sale_id = db.Column(db.Integer, db.ForeignKey('pos_sales.id'), nullable=True, index=True)
    error = db.Column(db.String(500), nullable=True)

    def to_dict(self):
        return {'id': self.id, 'kind': self.kind, 'order_token': self.order_token, 'status': self.status,
                'received_at': self.received_at.isoformat() if self.received_at else None,
                'processed_at': self.processed_at.isoformat() if self.processed_at else None,
                'sale_id': self.sale_id, 'error': self.error}
