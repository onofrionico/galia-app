"""Cena Magnolia: evento, horarios, opciones, reservas, comensales, historial, módulo Eventos y medio de seña

Revision ID: c1a0_dinner_reservations
Revises: c0a0_fudo_sales_in_cash
Create Date: 2026-11-30 12:00:00.000000

"""
from datetime import date, datetime

from alembic import op
import sqlalchemy as sa


revision = 'c1a0_dinner_reservations'
down_revision = 'c0a0_fudo_sales_in_cash'
branch_labels = None
depends_on = None

MODULE = ('Eventos', 'Eventos', 'Reservas de la cena Magnolia', '/cena-magnolia')
DEPOSIT_METHOD = 'Seña online (Mercado Pago)'
SLUG = 'magnolia'
SLOTS = (('20:30', 15), ('21:00', 15), ('21:30', 15), ('22:00', 15))


def upgrade():
    op.create_table(
        'dinner_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('slug', sa.String(40), nullable=False, unique=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('event_date', sa.Date(), nullable=False),
        sa.Column('includes', sa.JSON(), nullable=False),
        sa.Column('drink_description', sa.String(255), nullable=True),
        sa.Column('address', sa.String(255), nullable=True),
        sa.Column('menu_price', sa.Numeric(12, 2), nullable=False),
        sa.Column('pairing_price', sa.Numeric(12, 2), nullable=False),
        sa.Column('deposit_percent', sa.Integer(), nullable=False),
        sa.Column('total_capacity', sa.Integer(), nullable=False),
        sa.Column('hold_minutes', sa.Integer(), nullable=False),
        sa.Column('reservations_open', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('reservations_close_at', sa.DateTime(), nullable=True),
        sa.Column('deposit_payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('updated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
    )
    op.create_table(
        'dinner_slots',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('dinner_events.id'), nullable=False, index=True),
        sa.Column('label', sa.String(5), nullable=False),
        sa.Column('capacity', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
    )
    op.create_table(
        'dinner_options',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('dinner_events.id'), nullable=False, index=True),
        sa.Column('course', sa.String(12), nullable=False),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('description', sa.String(255), nullable=True),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        'dinner_reservations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('dinner_events.id'), nullable=False, index=True),
        sa.Column('slot_id', sa.Integer(), sa.ForeignKey('dinner_slots.id'), nullable=False, index=True),
        sa.Column('code', sa.String(12), nullable=False, unique=True),
        sa.Column('client_request_id', sa.String(64), nullable=True, unique=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('phone', sa.String(20), nullable=False),
        sa.Column('guests_count', sa.Integer(), nullable=False),
        sa.Column('total', sa.Numeric(12, 2), nullable=False),
        sa.Column('deposit', sa.Numeric(12, 2), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, index=True),
        sa.Column('hold_expires_at', sa.DateTime(), nullable=False),
        sa.Column('mp_preference_id', sa.String(120), nullable=True),
        sa.Column('init_point', sa.Text(), nullable=True),
        sa.Column('mp_payment_id', sa.String(80), nullable=True, index=True),
        sa.Column('mp_payment_status', sa.String(30), nullable=True),
        sa.Column('paid_amount', sa.Numeric(12, 2), nullable=True),
        sa.Column('paid_at', sa.DateTime(), nullable=True),
        sa.Column('email_sent_at', sa.DateTime(), nullable=True),
        sa.Column('email_error', sa.String(255), nullable=True),
        sa.Column('applied_payment_id', sa.Integer(), sa.ForeignKey('pos_payments.id'), nullable=True, index=True),
        sa.Column('cancelled_at', sa.DateTime(), nullable=True),
        sa.Column('cancelled_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('cancel_reason', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        'dinner_guests',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('reservation_id', sa.Integer(), sa.ForeignKey('dinner_reservations.id'), nullable=False,
                  index=True),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('starter_option_id', sa.Integer(), sa.ForeignKey('dinner_options.id'), nullable=False),
        sa.Column('main_option_id', sa.Integer(), sa.ForeignKey('dinner_options.id'), nullable=False),
        sa.Column('pairing', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('gluten_free', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('vegetarian', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('allergies', sa.String(255), nullable=True),
    )
    op.create_table(
        'dinner_change_log',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('event_id', sa.Integer(), sa.ForeignKey('dinner_events.id'), nullable=False, index=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('action', sa.String(40), nullable=False),
        sa.Column('detail', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )

    bind = op.get_bind()
    now = datetime.utcnow()
    name, display, description, route = MODULE
    modules = sa.table('modules', sa.column('name', sa.String), sa.column('display_name', sa.String),
                       sa.column('description', sa.Text), sa.column('icon', sa.String),
                       sa.column('category', sa.String), sa.column('route', sa.String),
                       sa.column('is_active', sa.Boolean), sa.column('created_at', sa.DateTime),
                       sa.column('updated_at', sa.DateTime))
    op.bulk_insert(modules, [{'name': name, 'display_name': display, 'description': description, 'icon': None,
                              'category': 'Operations', 'route': route, 'is_active': True, 'created_at': now,
                              'updated_at': now}])
    module_id = bind.execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': name}).scalar()
    role_permissions = sa.table('role_permissions', sa.column('role', sa.String), sa.column('module_id', sa.Integer),
                                sa.column('is_granted', sa.Boolean), sa.column('created_at', sa.DateTime),
                                sa.column('updated_at', sa.DateTime))
    op.bulk_insert(role_permissions, [
        {'role': 'admin', 'module_id': module_id, 'is_granted': True, 'created_at': now, 'updated_at': now},
        {'role': 'employee', 'module_id': module_id, 'is_granted': False, 'created_at': now, 'updated_at': now},
    ])

    payment_methods = sa.table('payment_methods', sa.column('name', sa.String), sa.column('kind', sa.String),
                               sa.column('position', sa.Integer), sa.column('is_active', sa.Boolean),
                               sa.column('invoiced_externally', sa.Boolean), sa.column('is_mercadopago', sa.Boolean))
    method_id = bind.execute(sa.text('SELECT id FROM payment_methods WHERE name = :n'),
                             {'n': DEPOSIT_METHOD}).scalar()
    if method_id is None:
        op.bulk_insert(payment_methods, [{'name': DEPOSIT_METHOD, 'kind': 'other', 'position': 99, 'is_active': False,
                                          'invoiced_externally': True, 'is_mercadopago': False}])
        method_id = bind.execute(sa.text('SELECT id FROM payment_methods WHERE name = :n'),
                                 {'n': DEPOSIT_METHOD}).scalar()

    events = sa.table('dinner_events', sa.column('slug', sa.String), sa.column('name', sa.String),
                      sa.column('event_date', sa.Date), sa.column('includes', sa.JSON),
                      sa.column('menu_price', sa.Numeric), sa.column('pairing_price', sa.Numeric),
                      sa.column('deposit_percent', sa.Integer), sa.column('total_capacity', sa.Integer),
                      sa.column('hold_minutes', sa.Integer), sa.column('reservations_open', sa.Boolean),
                      sa.column('deposit_payment_method_id', sa.Integer))
    op.bulk_insert(events, [{'slug': SLUG, 'name': 'Magnolia Cocina × Galia', 'event_date': date(2026, 12, 11),
                             'includes': ['Bebida', 'Postre (se elige en la cena)', 'Café', 'Agua libre'],
                             'menu_price': 55000, 'pairing_price': 15000, 'deposit_percent': 50,
                             'total_capacity': 50, 'hold_minutes': 15, 'reservations_open': False,
                             'deposit_payment_method_id': method_id}])
    event_id = bind.execute(sa.text('SELECT id FROM dinner_events WHERE slug = :s'), {'s': SLUG}).scalar()
    slots = sa.table('dinner_slots', sa.column('event_id', sa.Integer), sa.column('label', sa.String),
                     sa.column('capacity', sa.Integer), sa.column('position', sa.Integer))
    op.bulk_insert(slots, [{'event_id': event_id, 'label': label, 'capacity': capacity, 'position': position}
                           for position, (label, capacity) in enumerate(SLOTS)])


def downgrade():
    bind = op.get_bind()
    module_id = bind.execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': MODULE[0]}).scalar()
    if module_id is not None:
        bind.execute(sa.text('DELETE FROM user_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM role_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM modules WHERE id = :m'), {'m': module_id})
    op.drop_table('dinner_change_log')
    op.drop_table('dinner_guests')
    op.drop_table('dinner_reservations')
    op.drop_table('dinner_options')
    op.drop_table('dinner_slots')
    op.drop_table('dinner_events')
    used = bind.execute(sa.text('SELECT COUNT(*) FROM pos_payments p JOIN payment_methods m '
                                'ON m.id = p.payment_method_id WHERE m.name = :n'), {'n': DEPOSIT_METHOD}).scalar()
    if not used:
        bind.execute(sa.text('DELETE FROM payment_methods WHERE name = :n'), {'n': DEPOSIT_METHOD})
