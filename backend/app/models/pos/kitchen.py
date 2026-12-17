from app.extensions import db

KITCHEN_TICKET_STATUSES = ('new', 'in_progress', 'ready', 'delivered', 'cancelled')
KITCHEN_ALERTS = ('void', 'note')


class KitchenTicket(db.Model):
    """Comanda de la pantalla de cocina: los ítems de una tanda de una venta para una estación.

    El estado se deriva de sus ítems activos (services/kitchen/service.refresh). `sale_id` es la venta donde se
    confirmó la tanda; si después se divide, cada ítem sigue con su comanda y se informa en la venta donde está.
    """
    __tablename__ = 'kitchen_tickets'
    __table_args__ = (db.Index('ix_kitchen_tickets_station_status', 'station_id', 'status'),)

    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey('pos_sales.id'), nullable=False, index=True)
    station_id = db.Column(db.Integer, db.ForeignKey('print_stations.id'), nullable=False)
    batch = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(12), nullable=False, default='new')
    # Algo cambió después de mostrarla (anulación o nota nueva): la tarjeta lo resalta hasta que la tocan.
    alert = db.Column(db.String(10), nullable=True)
    is_practice = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, index=True)
    started_at = db.Column(db.DateTime, nullable=True)
    ready_at = db.Column(db.DateTime, nullable=True)
    delivered_at = db.Column(db.DateTime, nullable=True)

    sale = db.relationship('PosSale')
    station = db.relationship('PrintStation')
    items = db.relationship('PosSaleItem', back_populates='kitchen_ticket', order_by='PosSaleItem.id')
