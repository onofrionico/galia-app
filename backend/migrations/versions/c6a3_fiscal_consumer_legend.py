"""Leyenda de Defensa del Consumidor al pie de los comprobantes

Revision ID: c6a3_fiscal_consumer_legend
Revises: c6a2_dinner_option_course_length
Create Date: 2026-12-09 12:00:00.000000

ARCA pide imprimir en los comprobantes la leyenda de Orientación al Consumidor. Cada razón social la puede
editar; las existentes arrancan con la de Provincia de Buenos Aires.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a3_fiscal_consumer_legend'
down_revision = 'c6a2_dinner_option_course_length'
branch_labels = None
depends_on = None

LEGEND = 'Orientación al Consumidor Provincia de Buenos Aires Linea: 148'


def upgrade():
    with op.batch_alter_table('fiscal_settings') as batch:
        batch.add_column(sa.Column('consumer_legend', sa.String(300), nullable=True))
    fiscal_settings = sa.table('fiscal_settings', sa.column('consumer_legend', sa.String))
    op.execute(fiscal_settings.update().values(consumer_legend=LEGEND))


def downgrade():
    with op.batch_alter_table('fiscal_settings') as batch:
        batch.drop_column('consumer_legend')
