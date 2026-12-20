"""Cena pop-up Magnolia Cocina × Galia: evento, horarios, opciones del menú, reservas y comensales.

Precios, cupos, horarios y platos viven acá (los carga la migración y se editan desde Galia); nunca en el código.
"""
from datetime import datetime

from app.extensions import db

RESERVATION_STATUSES = ('pendiente', 'confirmada', 'vencida', 'cancelada', 'pagada_sin_lugar')
# web: la hizo el cliente en la landing; manual: la cargó alguien de Galia (WhatsApp, teléfono, en persona).
RESERVATION_SOURCES = ('web', 'manual')
COURSES = ('entrada', 'principal')  # obligatorios para abrir reservas
KIDS_COURSE = 'infantil'  # plato principal del menú infantil (obligatorio para ofrecer menú infantil)
KIDS_COURSES = ('infantil_entrada', 'infantil', 'infantil_postre')  # menú infantil completo
# Menú sin TACC: al marcarlo, el comensal elige entre estas opciones en lugar de las comunes (cada paso
# solo si hay opciones cargadas; sin entradas/principales sin TACC se usan las comunes).
GLUTEN_FREE_COURSES = ('sin_tacc_entrada', 'sin_tacc', 'sin_tacc_postre')
EXTRA_COURSES = ('cortesia', 'vegetariano', 'postre')  # cortesía y vegetariano informativos; postre a elegir si hay
OPTION_COURSES = COURSES + KIDS_COURSES + GLUTEN_FREE_COURSES + EXTRA_COURSES


class DinnerEvent(db.Model):
    __tablename__ = 'dinner_events'
    __table_args__ = (db.UniqueConstraint('series', 'event_date', name='uq_dinner_events_series_date'),)

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(40), nullable=False, unique=True)
    # Cada fecha es una edición; las de una misma serie comparten la landing (/magnolia muestra la próxima).
    series = db.Column(db.String(40), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    event_date = db.Column(db.Date, nullable=False)
    includes = db.Column(db.JSON, nullable=False, default=list)
    drink_description = db.Column(db.String(255), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    menu_price = db.Column(db.Numeric(12, 2), nullable=False)
    pairing_price = db.Column(db.Numeric(12, 2), nullable=False)
    kids_menu_price = db.Column(db.Numeric(12, 2), nullable=True)
    deposit_percent = db.Column(db.Integer, nullable=False)
    total_capacity = db.Column(db.Integer, nullable=False)
    hold_minutes = db.Column(db.Integer, nullable=False)
    reservations_open = db.Column(db.Boolean, nullable=False, default=False)
    reservations_close_at = db.Column(db.DateTime, nullable=True)
    deposit_payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=True)
    # Producto del POS con el que se cobra el menú esa noche: sus ventas van a la caja del evento.
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=True)
    updated_at = db.Column(db.DateTime, nullable=True)
    updated_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    slots = db.relationship('DinnerSlot', order_by='DinnerSlot.position', back_populates='event')
    options = db.relationship('DinnerOption', order_by='(DinnerOption.course, DinnerOption.position, DinnerOption.id)',
                              back_populates='event')
    deposit_payment_method = db.relationship('PaymentMethod')
    product = db.relationship('Product')


class DinnerSlot(db.Model):
    __tablename__ = 'dinner_slots'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('dinner_events.id'), nullable=False, index=True)
    label = db.Column(db.String(5), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)

    event = db.relationship('DinnerEvent', back_populates='slots')


class DinnerOption(db.Model):
    __tablename__ = 'dinner_options'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('dinner_events.id'), nullable=False, index=True)
    course = db.Column(db.String(20), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    position = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    event = db.relationship('DinnerEvent', back_populates='options')


class DinnerReservation(db.Model):
    __tablename__ = 'dinner_reservations'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('dinner_events.id'), nullable=False, index=True)
    slot_id = db.Column(db.Integer, db.ForeignKey('dinner_slots.id'), nullable=False, index=True)
    code = db.Column(db.String(12), nullable=False, unique=True)
    client_request_id = db.Column(db.String(64), nullable=True, unique=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=True)  # obligatorio en la landing; opcional en las cargadas a mano
    phone = db.Column(db.String(20), nullable=True)  # obligatorio en la landing; opcional en las cargadas a mano
    guests_count = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Numeric(12, 2), nullable=False)
    deposit = db.Column(db.Numeric(12, 2), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='pendiente', index=True)
    hold_expires_at = db.Column(db.DateTime, nullable=False)
    mp_preference_id = db.Column(db.String(120), nullable=True)
    init_point = db.Column(db.Text, nullable=True)
    mp_payment_id = db.Column(db.String(80), nullable=True, index=True)
    mp_payment_status = db.Column(db.String(30), nullable=True)
    paid_amount = db.Column(db.Numeric(12, 2), nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)
    email_sent_at = db.Column(db.DateTime, nullable=True)
    email_error = db.Column(db.String(255), nullable=True)
    applied_payment_id = db.Column(db.Integer, db.ForeignKey('pos_payments.id'), nullable=True, index=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    cancelled_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    cancel_reason = db.Column(db.String(255), nullable=True)
    # Solo si había seña pagada: lo que se le avisó al cliente (la devolución se hace a mano en Mercado Pago).
    deposit_refunded = db.Column(db.Boolean, nullable=True)
    cancel_email_sent_at = db.Column(db.DateTime, nullable=True)
    cancel_email_error = db.Column(db.String(255), nullable=True)
    # Invitación a Mis cafecitos (una sola vez por mail, aunque reserve en varias ediciones).
    loyalty_invite_sent_at = db.Column(db.DateTime, nullable=True)
    source = db.Column(db.String(20), nullable=False, default='web', server_default='web')
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)  # solo en las cargadas a mano
    notes = db.Column(db.String(255), nullable=True)  # nota interna, no se le muestra al cliente
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    event = db.relationship('DinnerEvent')
    slot = db.relationship('DinnerSlot')
    guests = db.relationship('DinnerGuest', order_by='DinnerGuest.position', back_populates='reservation',
                             cascade='all, delete-orphan')
    applied_payment = db.relationship('PosPayment')
    creator = db.relationship('User', foreign_keys=[created_by])


class DinnerGuest(db.Model):
    __tablename__ = 'dinner_guests'

    id = db.Column(db.Integer, primary_key=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey('dinner_reservations.id'), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False)
    is_child = db.Column(db.Boolean, nullable=False, default=False)
    starter_option_id = db.Column(db.Integer, db.ForeignKey('dinner_options.id'), nullable=True)
    main_option_id = db.Column(db.Integer, db.ForeignKey('dinner_options.id'), nullable=False)
    dessert_option_id = db.Column(db.Integer, db.ForeignKey('dinner_options.id'), nullable=True)
    pairing = db.Column(db.Boolean, nullable=False, default=False)
    gluten_free = db.Column(db.Boolean, nullable=False, default=False)
    vegetarian = db.Column(db.Boolean, nullable=False, default=False)
    allergies = db.Column(db.String(255), nullable=True)

    reservation = db.relationship('DinnerReservation', back_populates='guests')
    starter = db.relationship('DinnerOption', foreign_keys=[starter_option_id])
    main = db.relationship('DinnerOption', foreign_keys=[main_option_id])
    dessert = db.relationship('DinnerOption', foreign_keys=[dessert_option_id])

    @property
    def starter_label(self):
        """La entrada del adulto, o la entrada infantil si la hay, o "Menú infantil" como fallback."""
        if self.starter:
            return self.starter.name
        return 'Menú infantil' if self.is_child else ''


class DinnerChangeLog(db.Model):
    __tablename__ = 'dinner_change_log'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('dinner_events.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    action = db.Column(db.String(40), nullable=False)
    detail = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
