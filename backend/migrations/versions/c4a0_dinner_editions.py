"""Cena Magnolia: ediciones (una cena por fecha, agrupadas por serie)

Revision ID: c4a0_dinner_editions
Revises: c3a0_dinner_cancel_email
Create Date: 2026-12-02 10:00:00.000000

Solo agrega la columna `series` (y una sola cena por día en cada serie); la cena existente queda en la serie
'magnolia'. No toca reservas.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c4a0_dinner_editions'
down_revision = 'c3a0_dinner_cancel_email'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_events') as batch:
        batch.add_column(sa.Column('series', sa.String(40), nullable=True))
    op.execute("UPDATE dinner_events SET series = 'magnolia'")
    with op.batch_alter_table('dinner_events') as batch:
        batch.alter_column('series', existing_type=sa.String(40), nullable=False)
        batch.create_index('ix_dinner_events_series', ['series'])
        batch.create_unique_constraint('uq_dinner_events_series_date', ['series', 'event_date'])


def downgrade():
    with op.batch_alter_table('dinner_events') as batch:
        batch.drop_constraint('uq_dinner_events_series_date', type_='unique')
        batch.drop_index('ix_dinner_events_series')
        batch.drop_column('series')
