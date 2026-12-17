"""Pantalla de cocina: comandas por estación, horas de cada paso y módulo Cocina

Revision ID: c6a9_kitchen_display
Revises: c6a8_dinner_manual_reservations
Create Date: 2026-12-17 18:00:00.000000

Cada estación elige si las comandas salen por impresora, por pantalla o por las dos (por defecto, como hasta
ahora: solo impresora). Las comandas de pantalla (`kitchen_tickets`) agrupan los ítems de una tanda por
estación, y cada ítem guarda cuándo se empezó, cuándo quedó listo y cuándo se entregó.
"""
from datetime import datetime

from alembic import op
import sqlalchemy as sa


revision = 'c6a9_kitchen_display'
down_revision = 'c6a8_dinner_manual_reservations'
branch_labels = None
depends_on = None

MODULE = ('Cocina', 'Cocina', 'Pantalla de comandas de cocina y barra', '/cocina')
ITEM_USER_COLUMNS = ('prep_started_by', 'prep_ready_by', 'delivered_by')


def upgrade():
    with op.batch_alter_table('print_stations') as batch:
        batch.add_column(sa.Column('prints_orders', sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column('screen_enabled', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column('warn_after_minutes', sa.Integer(), nullable=False, server_default='8'))
        batch.add_column(sa.Column('late_after_minutes', sa.Integer(), nullable=False, server_default='15'))
        batch.add_column(sa.Column('screen_seen_at', sa.DateTime(), nullable=True))

    op.create_table(
        'kitchen_tickets',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('sale_id', sa.Integer(), sa.ForeignKey('pos_sales.id'), nullable=False),
        sa.Column('station_id', sa.Integer(), sa.ForeignKey('print_stations.id'), nullable=False),
        sa.Column('batch', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(12), nullable=False, server_default='new'),
        sa.Column('alert', sa.String(10), nullable=True),
        sa.Column('is_practice', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('ready_at', sa.DateTime(), nullable=True),
        sa.Column('delivered_at', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_kitchen_tickets_sale_id', 'kitchen_tickets', ['sale_id'])
    op.create_index('ix_kitchen_tickets_created_at', 'kitchen_tickets', ['created_at'])
    op.create_index('ix_kitchen_tickets_station_status', 'kitchen_tickets', ['station_id', 'status'])

    with op.batch_alter_table('pos_sale_items') as batch:
        batch.add_column(sa.Column('kitchen_ticket_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('prep_started_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('prep_started_by', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('prep_ready_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('prep_ready_by', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('delivered_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('delivered_by', sa.Integer(), nullable=True))
        batch.create_index('ix_pos_sale_items_kitchen_ticket_id', ['kitchen_ticket_id'])
        batch.create_foreign_key('fk_pos_sale_items_kitchen_ticket', 'kitchen_tickets', ['kitchen_ticket_id'], ['id'])
        for column in ITEM_USER_COLUMNS:
            batch.create_foreign_key(f'fk_pos_sale_items_{column}', 'users', [column], ['id'])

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
    module_id = op.get_bind().execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': name}).scalar()
    role_permissions = sa.table('role_permissions', sa.column('role', sa.String), sa.column('module_id', sa.Integer),
                                sa.column('is_granted', sa.Boolean), sa.column('created_at', sa.DateTime),
                                sa.column('updated_at', sa.DateTime))
    op.bulk_insert(role_permissions, [
        {'role': 'admin', 'module_id': module_id, 'is_granted': True, 'created_at': now, 'updated_at': now},
        {'role': 'employee', 'module_id': module_id, 'is_granted': False, 'created_at': now, 'updated_at': now},
    ])


def downgrade():
    bind = op.get_bind()
    module_id = bind.execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': MODULE[0]}).scalar()
    if module_id is not None:
        bind.execute(sa.text('DELETE FROM user_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM role_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM modules WHERE id = :m'), {'m': module_id})
    with op.batch_alter_table('pos_sale_items') as batch:
        for column in reversed(ITEM_USER_COLUMNS):
            batch.drop_constraint(f'fk_pos_sale_items_{column}', type_='foreignkey')
        batch.drop_constraint('fk_pos_sale_items_kitchen_ticket', type_='foreignkey')
        batch.drop_index('ix_pos_sale_items_kitchen_ticket_id')
        for column in ('delivered_by', 'delivered_at', 'prep_ready_by', 'prep_ready_at', 'prep_started_by',
                       'prep_started_at', 'kitchen_ticket_id'):
            batch.drop_column(column)
    op.drop_index('ix_kitchen_tickets_station_status', 'kitchen_tickets')
    op.drop_index('ix_kitchen_tickets_created_at', 'kitchen_tickets')
    op.drop_index('ix_kitchen_tickets_sale_id', 'kitchen_tickets')
    op.drop_table('kitchen_tickets')
    with op.batch_alter_table('print_stations') as batch:
        for column in ('screen_seen_at', 'late_after_minutes', 'warn_after_minutes', 'screen_enabled',
                       'prints_orders'):
            batch.drop_column(column)
