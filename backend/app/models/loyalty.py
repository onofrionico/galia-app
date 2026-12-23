"""Fidelización: clientes, premios, libro de movimientos de cafecitos, configuración e historial."""
import secrets
import unicodedata
from datetime import datetime

from sqlalchemy import event

from app.extensions import db

MOVEMENT_KINDS = ('earn', 'earn_reversal', 'redeem', 'redeem_reversal', 'adjustment', 'welcome')

# Regalo de bienvenida: un solo movimiento `welcome` por cliente (índice único parcial).
WELCOME_KIND = 'welcome'
DEFAULT_WELCOME_CAFECITOS = 1


def normalize_search(text):
    """Minúsculas y sin acentos, para buscar 'lucia' y encontrar 'Lucía'."""
    decomposed = unicodedata.normalize('NFKD', text or '')
    return ''.join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def new_qr_token():
    return secrets.token_urlsafe(24)


class Customer(db.Model):
    __tablename__ = 'customers'

    id = db.Column(db.Integer, primary_key=True)
    # Nulo para quien se registró con su mail (código por correo) en vez de Google.
    google_sub = db.Column(db.String(255), unique=True, nullable=True)
    email = db.Column(db.String(255), nullable=True, index=True)
    first_name = db.Column(db.String(100), nullable=True)
    last_name = db.Column(db.String(100), nullable=True)
    phone = db.Column(db.String(30), nullable=True, index=True)
    search_text = db.Column(db.String(600), nullable=False, default='', index=True)
    qr_token = db.Column(db.String(64), unique=True, nullable=False, default=new_qr_token)
    terms_accepted_at = db.Column(db.DateTime, nullable=False)
    promo_opt_in_at = db.Column(db.DateTime, nullable=True)
    birth_date = db.Column(db.Date, nullable=True)
    referral_source = db.Column(db.String(30), nullable=True)
    signup_method = db.Column(db.String(10), nullable=False, default='google')
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def full_name(self):
        return ' '.join(p for p in (self.first_name, self.last_name) if p) or (self.email or '')

    def refresh_search_text(self):
        parts = [self.first_name, self.last_name, self.email, self.phone]
        self.search_text = normalize_search(' '.join(p for p in parts if p))


@event.listens_for(Customer, 'before_insert')
@event.listens_for(Customer, 'before_update')
def _customer_search_text(_mapper, _connection, target):
    target.refresh_search_text()
    if not target.qr_token:
        target.qr_token = new_qr_token()


REFERRAL_SOURCES = ('instagram', 'recomendacion', 'paso_por_la_puerta', 'google', 'otro')
SIGNUP_METHODS = ('google', 'email')


class CustomerLoginCode(db.Model):
    """Código de 6 dígitos que mandamos por mail para entrar sin Google. Se guarda solo su hash."""
    __tablename__ = 'customer_login_codes'

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, index=True)
    code_hash = db.Column(db.String(64), nullable=False)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


reward_variants = db.Table(
    'loyalty_reward_variants',
    db.Column('reward_id', db.Integer, db.ForeignKey('loyalty_rewards.id', ondelete='CASCADE'), primary_key=True),
    db.Column('product_variant_id', db.Integer, db.ForeignKey('product_variants.id', ondelete='CASCADE'),
              primary_key=True),
)

reward_categories = db.Table(
    'loyalty_reward_categories',
    db.Column('reward_id', db.Integer, db.ForeignKey('loyalty_rewards.id', ondelete='CASCADE'), primary_key=True),
    db.Column('category_id', db.Integer, db.ForeignKey('product_categories.id', ondelete='CASCADE'),
              primary_key=True),
)


class Reward(db.Model):
    """Premio canjeable por cualquiera de sus productos: variantes sueltas y/o categorías enteras."""
    __tablename__ = 'loyalty_rewards'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    cost = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    position = db.Column(db.Integer, nullable=False, default=0)
    # Cuándo se puede canjear (hora de Argentina). Todo nulo = siempre. Ver services/loyalty/schedule.py.
    # Días ISO separados por coma ("1,2,3,4" = lunes a jueves); nulo = todos los días.
    available_weekdays = db.Column(db.String(20), nullable=True)
    # Franja horaria: desde (incluida) hasta (excluida). Las dos o ninguna.
    available_from = db.Column(db.Time, nullable=True)
    available_until = db.Column(db.Time, nullable=True)
    # Período: las dos fechas incluidas. Cualquiera puede ser nula (sin inicio o sin fin).
    starts_on = db.Column(db.Date, nullable=True)
    ends_on = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    variants = db.relationship('ProductVariant', secondary=reward_variants)
    categories = db.relationship('ProductCategory', secondary=reward_categories)

    @property
    def weekdays(self):
        """Días ISO (1 = lunes … 7 = domingo) en los que se canjea; lista vacía = todos."""
        return sorted({int(d) for d in (self.available_weekdays or '').split(',') if d.strip()})

    def eligible_variants(self):
        """Variantes activas (de productos activos) que puede entregar hoy, sin repetir."""
        from app.models import Product, ProductVariant
        category_ids = [c.id for c in self.categories if c.is_active]
        variant_ids = [v.id for v in self.variants]
        if not category_ids and not variant_ids:
            return []
        query = ProductVariant.query.join(Product).filter(
            ProductVariant.is_active.is_(True), Product.is_active.is_(True),
            db.or_(Product.category_id.in_(category_ids), ProductVariant.id.in_(variant_ids)))
        return query.order_by(Product.name, ProductVariant.name, ProductVariant.id).all()

    def is_eligible(self, variant):
        if variant.id in {v.id for v in self.variants}:
            return True
        return any(c.is_active and c.id == variant.product.category_id for c in self.categories)


class LoyaltyMovement(db.Model):
    __tablename__ = 'loyalty_movements'
    __table_args__ = (
        db.Index('uq_loyalty_movements_welcome_once', 'customer_id', unique=True,
                 postgresql_where=db.text("kind = 'welcome'"), sqlite_where=db.text("kind = 'welcome'")),
    )

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    pos_sale_id = db.Column(db.Integer, db.ForeignKey('pos_sales.id'), nullable=True, index=True)
    pos_sale_item_id = db.Column(db.Integer, db.ForeignKey('pos_sale_items.id'), nullable=True, index=True)
    reward_id = db.Column(db.Integer, db.ForeignKey('loyalty_rewards.id'), nullable=True)
    reward_cost = db.Column(db.Integer, nullable=True)
    pesos_value = db.Column(db.Numeric(12, 2), nullable=True)
    reversal_of_id = db.Column(db.Integer, db.ForeignKey('loyalty_movements.id'), nullable=True, index=True)
    reason = db.Column(db.String(255), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    customer = db.relationship('Customer')
    reward = db.relationship('Reward')
    pos_sale_item = db.relationship('PosSaleItem')


class LoyaltySettings(db.Model):
    __tablename__ = 'loyalty_settings'

    id = db.Column(db.Integer, primary_key=True)
    active_days = db.Column(db.Integer, nullable=False, default=30)
    # El QR de "Mis cafecitos" sólo sirve si la caja tiene lector; sin lector confunde al cliente.
    show_qr = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # Cafecitos de regalo al registrarse en "Mis cafecitos". 0 = no se regala nada.
    welcome_cafecitos = db.Column(db.Integer, nullable=False, default=DEFAULT_WELCOME_CAFECITOS, server_default='1')
    updated_at = db.Column(db.DateTime, nullable=True)
    updated_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    @classmethod
    def get(cls):
        row = cls.query.order_by(cls.id).first()
        if row is None:
            row = cls(active_days=30, show_qr=False, welcome_cafecitos=DEFAULT_WELCOME_CAFECITOS)
            db.session.add(row)
            db.session.commit()
        return row


class LoyaltyChangeLog(db.Model):
    __tablename__ = 'loyalty_change_log'

    id = db.Column(db.Integer, primary_key=True)
    entity = db.Column(db.String(30), nullable=False, index=True)
    entity_id = db.Column(db.Integer, nullable=True)
    field = db.Column(db.String(50), nullable=True)
    old_value = db.Column(db.Text, nullable=True)
    new_value = db.Column(db.Text, nullable=True)
    reason = db.Column(db.String(255), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    user = db.relationship('User')
