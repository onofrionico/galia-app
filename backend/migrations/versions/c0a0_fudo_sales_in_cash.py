"""Ventas de Fudo en el arqueo: caja de cada venta, detalle de pagos, mapeo de medios y módulo POSFudoMap

Revision ID: c0a0_fudo_sales_in_cash
Revises: b9b0_cash_backdated_open
Create Date: 2026-11-29 12:00:00.000000

"""
from datetime import datetime

from alembic import op
import sqlalchemy as sa


revision = 'c0a0_fudo_sales_in_cash'
down_revision = 'b9b0_cash_backdated_open'
branch_labels = None
depends_on = None

MODULE = ('POSFudoMap', 'Medios de Fudo', 'Mapeo de medios de pago de Fudo al arqueo', '/pos/config/fudo')

# Valores iniciales (editables desde la app). Medio de Galia por nombre exacto; si no existe queda informativo.
INITIAL_MAPS = (
    ('Efectivo Pedidos Ya', 'Efectivo'),
    ('Efectivo', 'Efectivo'),
    ('Mercado pago', 'MercadoPago'),
    ('Getnetsantander', 'Débito'),
    ('Online Pedidos Ya', None),
    ('Cuenta dni', None),
)


def upgrade():
    with op.batch_alter_table('sales') as batch:
        batch.add_column(sa.Column('cash_session_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_sales_cash_session_id', 'cash_sessions', ['cash_session_id'], ['id'])
        batch.create_index('ix_sales_cash_session_id', ['cash_session_id'])
    op.add_column('cash_sessions', sa.Column('fudo_synced_at', sa.DateTime(), nullable=True))
    op.add_column('cash_registers', sa.Column('receives_fudo', sa.Boolean(), nullable=False,
                                              server_default=sa.false()))

    op.create_table(
        'sale_payments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('sale_id', sa.Integer(), sa.ForeignKey('sales.id', ondelete='CASCADE'), nullable=False),
        sa.Column('method_name', sa.String(100), nullable=False),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
    )
    op.create_index('ix_sale_payments_sale_id', 'sale_payments', ['sale_id'])
    maps = op.create_table(
        'fudo_payment_method_maps',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('fudo_name', sa.String(100), nullable=False, unique=True),
        sa.Column('payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
        sa.Column('updated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'fudo_payment_method_map_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('fudo_name', sa.String(100), nullable=False),
        sa.Column('old_value', sa.Integer(), nullable=True),
        sa.Column('new_value', sa.Integer(), nullable=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )

    bind = op.get_bind()
    now = datetime.utcnow()
    rows = []
    for fudo_name, galia_name in INITIAL_MAPS:
        method_id = None
        if galia_name:
            method_id = bind.execute(sa.text('SELECT id FROM payment_methods WHERE name = :n'),
                                     {'n': galia_name}).scalar()
        rows.append({'fudo_name': fudo_name, 'payment_method_id': method_id, 'updated_by': None, 'updated_at': now})
    op.bulk_insert(maps, rows)

    name, display, description, route = MODULE
    if bind.execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': name}).scalar() is None:
        modules = sa.table('modules', sa.column('name', sa.String), sa.column('display_name', sa.String),
                           sa.column('description', sa.Text), sa.column('icon', sa.String),
                           sa.column('category', sa.String), sa.column('route', sa.String),
                           sa.column('is_active', sa.Boolean), sa.column('created_at', sa.DateTime),
                           sa.column('updated_at', sa.DateTime))
        op.bulk_insert(modules, [{'name': name, 'display_name': display, 'description': description, 'icon': None,
                                  'category': 'Operations', 'route': route, 'is_active': True, 'created_at': now,
                                  'updated_at': now}])


def downgrade():
    bind = op.get_bind()
    module_id = bind.execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': MODULE[0]}).scalar()
    if module_id is not None:
        bind.execute(sa.text('DELETE FROM user_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM role_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM modules WHERE id = :m'), {'m': module_id})
    op.drop_table('fudo_payment_method_map_events')
    op.drop_table('fudo_payment_method_maps')
    op.drop_index('ix_sale_payments_sale_id', table_name='sale_payments')
    op.drop_table('sale_payments')
    with op.batch_alter_table('cash_registers') as batch:
        batch.drop_column('receives_fudo')
    with op.batch_alter_table('cash_sessions') as batch:
        batch.drop_column('fudo_synced_at')
    with op.batch_alter_table('sales') as batch:
        batch.drop_index('ix_sales_cash_session_id')
        batch.drop_constraint('fk_sales_cash_session_id', type_='foreignkey')
        batch.drop_column('cash_session_id')
