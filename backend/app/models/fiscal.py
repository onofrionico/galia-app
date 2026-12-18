"""Facturación electrónica ARCA: configuración, token WSAA, clientes y comprobantes."""
from app.extensions import db

SETTINGS_ID = 1  # la razón social que existía antes de que hubiera varias
VOUCHER_TYPES = {1: ('invoice', 'A'), 3: ('credit_note', 'A'), 6: ('invoice', 'B'), 8: ('credit_note', 'B'),
                 11: ('invoice', 'C'), 13: ('credit_note', 'C')}
INVOICE_STATUSES = ('pending', 'authorized', 'rejected')
ENVIRONMENTS = ('homologacion', 'produccion')
EMITTER_CONDITIONS = ('monotributo', 'responsable_inscripto')
RECEIVER_CONDITIONS = ('consumidor_final', 'monotributo', 'responsable_inscripto', 'exento')
# Leyenda de Defensa del Consumidor que va al pie de cada comprobante (Provincia de Buenos Aires).
DEFAULT_CONSUMER_LEGEND = 'Orientación al Consumidor Provincia de Buenos Aires Linea: 148'


class FiscalSettings(db.Model):
    """Una razón social que factura (emisor): datos, punto de venta, certificados y límite anual.

    Puede haber varias; la predeterminada (`is_default`) factura todo lo que no tenga otra derivación por medio
    de pago. Las claves privadas van cifradas."""
    __tablename__ = 'fiscal_settings'

    id = db.Column(db.Integer, primary_key=True)
    alias = db.Column(db.String(60), nullable=True)
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    # Tope de facturación de 12 meses (el de la categoría de monotributo), controlado en cada período de
    # recategorización (julio–junio y enero–diciembre), y aviso al llegar al %.
    annual_limit = db.Column(db.Numeric(14, 2), nullable=True)
    limit_warning_pct = db.Column(db.Integer, nullable=False, default=80)
    # Último aviso enviado ('warning' | 'exceeded') y de qué período ('AAAA-06' o 'AAAA-12', el mes del corte):
    # no se repite el mismo aviso en el mismo período.
    limit_alert_level = db.Column(db.String(10), nullable=True)
    limit_alert_period = db.Column(db.String(7), nullable=True)
    # Última sincronización completa con ARCA (comprobantes de todos sus puntos de venta) y su resultado.
    arca_synced_at = db.Column(db.DateTime, nullable=True)
    arca_sync_error = db.Column(db.String(500), nullable=True)
    cuit = db.Column(db.String(11), nullable=True)
    business_name = db.Column(db.String(120), nullable=True)
    address = db.Column(db.String(200), nullable=True)
    gross_income = db.Column(db.String(40), nullable=True)
    activity_start = db.Column(db.Date, nullable=True)
    iva_condition = db.Column(db.String(30), nullable=False, default='monotributo')
    point_of_sale = db.Column(db.Integer, nullable=True)
    environment = db.Column(db.String(15), nullable=False, default='homologacion')
    cf_id_threshold = db.Column(db.Numeric(14, 2), nullable=True)
    default_iva_rate = db.Column(db.Numeric(5, 2), nullable=False, default=21)
    # Leyenda al pie del comprobante (Defensa del Consumidor). Vacía = sin leyenda.
    consumer_legend = db.Column(db.String(300), nullable=True, default=DEFAULT_CONSUMER_LEGEND)
    homo_private_key = db.Column(db.Text, nullable=True)
    homo_csr = db.Column(db.Text, nullable=True)
    homo_certificate = db.Column(db.Text, nullable=True)
    homo_cert_expires_at = db.Column(db.DateTime, nullable=True)
    prod_private_key = db.Column(db.Text, nullable=True)
    prod_csr = db.Column(db.Text, nullable=True)
    prod_certificate = db.Column(db.Text, nullable=True)
    prod_cert_expires_at = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(db.DateTime, nullable=True)

    @staticmethod
    def prefix(environment):
        return 'homo' if environment == 'homologacion' else 'prod'

    def credential(self, environment, name):
        return getattr(self, f'{self.prefix(environment)}_{name}')

    def set_credential(self, environment, name, value):
        setattr(self, f'{self.prefix(environment)}_{name}', value)

    @property
    def display_name(self):
        return self.alias or self.business_name or f'Razón social #{self.id}'


FiscalEmitter = FiscalSettings


class ArcaToken(db.Model):
    __tablename__ = 'arca_tokens'
    __table_args__ = (db.UniqueConstraint('emitter_id', 'service', 'environment',
                                          name='uq_arca_tokens_emitter_service_env'),)

    id = db.Column(db.Integer, primary_key=True)
    emitter_id = db.Column(db.Integer, db.ForeignKey('fiscal_settings.id'), nullable=False)
    service = db.Column(db.String(20), nullable=False)
    environment = db.Column(db.String(15), nullable=False)
    token = db.Column(db.Text, nullable=False)
    sign = db.Column(db.Text, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)


class FiscalCustomer(db.Model):
    __tablename__ = 'fiscal_customers'
    __table_args__ = (db.UniqueConstraint('doc_type', 'doc_number', name='uq_fiscal_customers_doc'),)

    id = db.Column(db.Integer, primary_key=True)
    doc_type = db.Column(db.String(5), nullable=False)
    doc_number = db.Column(db.String(11), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    iva_condition = db.Column(db.String(30), nullable=False)
    address = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False)

    def to_dict(self):
        return {'id': self.id, 'doc_type': self.doc_type, 'doc_number': self.doc_number, 'name': self.name,
                'iva_condition': self.iva_condition, 'address': self.address}


class Invoice(db.Model):
    __tablename__ = 'invoices'
    __table_args__ = (
        db.Index('ix_invoices_sale_id', 'sale_id'),
        db.Index('ix_invoices_related_invoice_id', 'related_invoice_id'),
        db.Index('ix_invoices_emitter_date', 'emitter_id', 'voucher_date'),
        # Nunca dos comprobantes autorizados con el mismo número (cada razón social numera por su lado).
        db.Index('uq_invoices_authorized_number', 'emitter_id', 'environment', 'point_of_sale', 'voucher_type',
                 'number', unique=True, postgresql_where=db.text("status = 'authorized'"),
                 sqlite_where=db.text("status = 'authorized'")),
    )

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(15), nullable=False)
    emitter_id = db.Column(db.Integer, db.ForeignKey('fiscal_settings.id'), nullable=False)
    voucher_type = db.Column(db.Integer, nullable=False)
    environment = db.Column(db.String(15), nullable=False)
    point_of_sale = db.Column(db.Integer, nullable=False)
    number = db.Column(db.Integer, nullable=False)
    sale_id = db.Column(db.Integer, db.ForeignKey('pos_sales.id'), nullable=True)
    # Factura de la venta de una gift card (no es una venta del POS: sale_id queda vacío).
    gift_card_id = db.Column(db.Integer, db.ForeignKey('gift_cards.id'), nullable=True, index=True)
    related_invoice_id = db.Column(db.Integer, db.ForeignKey('invoices.id'), nullable=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('fiscal_customers.id'), nullable=True)
    receiver_doc_type = db.Column(db.Integer, nullable=False)
    receiver_doc_number = db.Column(db.String(11), nullable=False)
    receiver_name = db.Column(db.String(120), nullable=False)
    receiver_iva_condition = db.Column(db.String(30), nullable=False)
    receiver_address = db.Column(db.String(200), nullable=True)
    detail_mode = db.Column(db.String(10), nullable=False)
    lines = db.Column(db.JSON, nullable=False)
    total = db.Column(db.Numeric(14, 2), nullable=False)
    net = db.Column(db.Numeric(14, 2), nullable=False)
    iva = db.Column(db.Numeric(14, 2), nullable=False)
    iva_rate = db.Column(db.Numeric(5, 2), nullable=False)
    voucher_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(10), nullable=False)
    cae = db.Column(db.String(20), nullable=True)
    cae_due = db.Column(db.Date, nullable=True)
    arca_result = db.Column(db.JSON, nullable=True)
    request = db.Column(db.JSON, nullable=False)
    error = db.Column(db.String(500), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)
    authorized_at = db.Column(db.DateTime, nullable=True)

    sale = db.relationship('PosSale')
    emitter = db.relationship('FiscalSettings')
    related = db.relationship('Invoice', remote_side=[id])
    payments = db.relationship('InvoicePayment', backref='invoice', cascade='all, delete-orphan')

    @property
    def letter(self):
        return VOUCHER_TYPES[self.voucher_type][1]

    @property
    def is_credit_note(self):
        return VOUCHER_TYPES[self.voucher_type][0] == 'credit_note'

    @property
    def label(self):
        name = 'Nota de crédito' if self.is_credit_note else 'Factura'
        return f'{name} {self.letter} {self.point_of_sale:05d}-{self.number:08d}'


class InvoicePayment(db.Model):
    __tablename__ = 'invoice_payments'

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey('invoices.id'), nullable=False, index=True)
    payment_id = db.Column(db.Integer, db.ForeignKey('pos_payments.id'), nullable=False, index=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)


# Notas de crédito (A, B, C, M y de crédito electrónica MiPyME) restan; facturas, notas de débito y recibos suman.
CREDIT_NOTE_TYPES = (3, 8, 13, 53, 203, 208, 213)
ARCA_SIGNS = {t: -1 for t in CREDIT_NOTE_TYPES}


class ArcaVoucher(db.Model):
    """Comprobante autorizado tal como lo informa ARCA, de cualquier sistema que facture con el CUIT de la razón
    social: Galia, MercadoPago, un posnet, Comprobantes en línea u otro software. Es la fuente de verdad de lo
    facturado. Llega por el web service (sincronización manual), por el archivo de "Mis Comprobantes" o al
    autorizar Galia una factura."""
    __tablename__ = 'arca_vouchers'
    __table_args__ = (
        db.UniqueConstraint('emitter_id', 'environment', 'point_of_sale', 'voucher_type', 'number',
                            name='uq_arca_vouchers_number'),
        db.Index('ix_arca_vouchers_emitter_date', 'emitter_id', 'environment', 'voucher_date'),
    )

    id = db.Column(db.Integer, primary_key=True)
    emitter_id = db.Column(db.Integer, db.ForeignKey('fiscal_settings.id'), nullable=False)
    environment = db.Column(db.String(15), nullable=False)
    point_of_sale = db.Column(db.Integer, nullable=False)
    voucher_type = db.Column(db.Integer, nullable=False)
    number = db.Column(db.Integer, nullable=False)
    voucher_date = db.Column(db.Date, nullable=False)
    total = db.Column(db.Numeric(14, 2), nullable=False)
    doc_type = db.Column(db.Integer, nullable=True)
    doc_number = db.Column(db.String(20), nullable=True)
    cae = db.Column(db.String(20), nullable=True)
    # El comprobante lo emitió Galia (lo sabemos sin preguntarle a ARCA) o vino de otro sistema.
    from_galia = db.Column(db.Boolean, nullable=False, default=False)
    loaded_from = db.Column(db.String(10), nullable=False, default='ws')  # galia | ws | csv
    fetched_at = db.Column(db.DateTime, nullable=False)

    @property
    def signed_total(self):
        return self.total * ARCA_SIGNS.get(self.voucher_type, 1)


class ArcaSyncCursor(db.Model):
    """Hasta qué número se trajo de ARCA cada punto de venta y tipo de comprobante de una razón social."""
    __tablename__ = 'arca_sync_cursors'
    __table_args__ = (db.UniqueConstraint('emitter_id', 'environment', 'point_of_sale', 'voucher_type',
                                          name='uq_arca_sync_cursors'),)

    id = db.Column(db.Integer, primary_key=True)
    emitter_id = db.Column(db.Integer, db.ForeignKey('fiscal_settings.id'), nullable=False)
    environment = db.Column(db.String(15), nullable=False)
    point_of_sale = db.Column(db.Integer, nullable=False)
    voucher_type = db.Column(db.Integer, nullable=False)
    synced_number = db.Column(db.Integer, nullable=False)  # traídos (o salteados por viejos) hasta este número
    last_number = db.Column(db.Integer, nullable=False)  # último autorizado según ARCA en la última consulta
    since = db.Column(db.Date, nullable=False)  # desde qué fecha se trae (lo anterior no se baja)
    updated_at = db.Column(db.DateTime, nullable=False)


class ArcaImport(db.Model):
    """Un archivo de "Mis Comprobantes" (emitidos) importado para una razón social."""
    __tablename__ = 'arca_imports'

    id = db.Column(db.Integer, primary_key=True)
    emitter_id = db.Column(db.Integer, db.ForeignKey('fiscal_settings.id'), nullable=False, index=True)
    filename = db.Column(db.String(200), nullable=True)
    date_from = db.Column(db.Date, nullable=True)  # primer y último comprobante del archivo
    date_to = db.Column(db.Date, nullable=True)
    rows = db.Column(db.Integer, nullable=False)
    inserted = db.Column(db.Integer, nullable=False)
    updated = db.Column(db.Integer, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)

    def to_dict(self):
        return {'id': self.id, 'filename': self.filename,
                'date_from': self.date_from.isoformat() if self.date_from else None,
                'date_to': self.date_to.isoformat() if self.date_to else None, 'rows': self.rows,
                'inserted': self.inserted, 'updated': self.updated, 'created_at': self.created_at.isoformat()}
