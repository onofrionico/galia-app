"""Cena Magnolia: IP de la reserva, para limitar los lugares apartados sin pagar por IP

Revision ID: c3a0_dinner_reservation_ip
Revises: c2a0_dinner_kids_menu
Create Date: 2026-12-01 18:00:00.000000

Solo agrega una columna nullable con su índice: no toca las reservas existentes.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c3a0_dinner_reservation_ip'
down_revision = 'c2a0_dinner_kids_menu'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.add_column(sa.Column('client_ip', sa.String(64), nullable=True))
        batch.create_index('ix_dinner_reservations_client_ip', ['client_ip'])


def downgrade():
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.drop_index('ix_dinner_reservations_client_ip')
        batch.drop_column('client_ip')
