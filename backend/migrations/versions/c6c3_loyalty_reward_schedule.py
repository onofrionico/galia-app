"""Fidelización: premios por días, franja horaria y período

Revision ID: c6c3_loyalty_reward_schedule
Revises: c6c2_caja_evento_medianoche
Create Date: 2026-12-23 16:30:00.000000

Cada premio puede canjearse solo ciertos días de la semana, en una franja horaria y entre dos fechas (hora de
Argentina). Las columnas son nulas: los premios que ya existen siguen canjeándose siempre, como hasta ahora.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6c3_loyalty_reward_schedule'
down_revision = 'c6c2_caja_evento_medianoche'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('loyalty_rewards') as batch:
        batch.add_column(sa.Column('available_weekdays', sa.String(length=20), nullable=True))
        batch.add_column(sa.Column('available_from', sa.Time(), nullable=True))
        batch.add_column(sa.Column('available_until', sa.Time(), nullable=True))
        batch.add_column(sa.Column('starts_on', sa.Date(), nullable=True))
        batch.add_column(sa.Column('ends_on', sa.Date(), nullable=True))


def downgrade():
    with op.batch_alter_table('loyalty_rewards') as batch:
        batch.drop_column('ends_on')
        batch.drop_column('starts_on')
        batch.drop_column('available_until')
        batch.drop_column('available_from')
        batch.drop_column('available_weekdays')
