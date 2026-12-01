"""Cena Magnolia: devolución de la seña y mail de cancelación

Revision ID: c3a0_dinner_cancel_email
Revises: c2a0_dinner_kids_menu
Create Date: 2026-12-01 16:00:00.000000

Solo agrega columnas nulas a dinner_reservations: no toca las reservas existentes.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c3a0_dinner_cancel_email'
down_revision = 'c2a0_dinner_kids_menu'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.add_column(sa.Column('deposit_refunded', sa.Boolean(), nullable=True))
        batch.add_column(sa.Column('cancel_email_sent_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('cancel_email_error', sa.String(255), nullable=True))


def downgrade():
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.drop_column('cancel_email_error')
        batch.drop_column('cancel_email_sent_at')
        batch.drop_column('deposit_refunded')
