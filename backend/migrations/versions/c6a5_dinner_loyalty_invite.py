"""Invitación a Mis cafecitos desde las reservas de la cena

Revision ID: c6a5_dinner_loyalty_invite
Revises: c6a4_cash_movement_pay_method
Create Date: 2026-12-10 19:00:00.000000

Marca cuándo se le mandó a quien reservó la invitación a sumarse a Mis cafecitos, para no mandarla dos veces.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a5_dinner_loyalty_invite'
down_revision = 'c6a4_cash_movement_pay_method'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.add_column(sa.Column('loyalty_invite_sent_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.drop_column('loyalty_invite_sent_at')
