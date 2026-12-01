"""Cena Magnolia: menú infantil (precio en el evento, comensal niño sin entrada)

Revision ID: c2a0_dinner_kids_menu
Revises: c1a0_dinner_reservations
Create Date: 2026-12-01 12:00:00.000000

Solo agrega columnas y permite que la entrada quede vacía: no toca las reservas existentes.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c2a0_dinner_kids_menu'
down_revision = 'c1a0_dinner_reservations'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_events') as batch:
        batch.add_column(sa.Column('kids_menu_price', sa.Numeric(12, 2), nullable=True))
    with op.batch_alter_table('dinner_guests') as batch:
        batch.add_column(sa.Column('is_child', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.alter_column('starter_option_id', existing_type=sa.Integer(), nullable=True)


def downgrade():
    with op.batch_alter_table('dinner_guests') as batch:
        batch.alter_column('starter_option_id', existing_type=sa.Integer(), nullable=False)
        batch.drop_column('is_child')
    with op.batch_alter_table('dinner_events') as batch:
        batch.drop_column('kids_menu_price')
