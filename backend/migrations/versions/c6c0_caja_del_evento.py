"""Caja del evento: las ventas de la cena se separan de las finanzas mensuales

Revision ID: c6c0_caja_del_evento
Revises: c6b1_kitchen_display
Create Date: 2026-12-18 16:00:00.000000

Cada edición de la cena puede tener su producto del POS (`dinner_events.product_id`). Las ventas cerradas del día
de la cena que tienen ese producto o una seña aplicada quedan marcadas en `sales.dinner_event_id`, y los reportes
mensuales las dejan afuera.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6c0_caja_del_evento'
down_revision = 'c6b1_kitchen_display'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_events') as batch:
        batch.add_column(sa.Column('product_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_dinner_events_product', 'products', ['product_id'], ['id'])
    with op.batch_alter_table('sales') as batch:
        batch.add_column(sa.Column('dinner_event_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_sales_dinner_event', 'dinner_events', ['dinner_event_id'], ['id'])
        batch.create_index('ix_sales_dinner_event_id', ['dinner_event_id'])


def downgrade():
    with op.batch_alter_table('sales') as batch:
        batch.drop_index('ix_sales_dinner_event_id')
        batch.drop_constraint('fk_sales_dinner_event', type_='foreignkey')
        batch.drop_column('dinner_event_id')
    with op.batch_alter_table('dinner_events') as batch:
        batch.drop_constraint('fk_dinner_events_product', type_='foreignkey')
        batch.drop_column('product_id')
