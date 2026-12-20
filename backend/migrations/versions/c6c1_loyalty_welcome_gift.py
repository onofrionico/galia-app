"""Fidelización: cafecito de regalo al registrarse en "Mis cafecitos"

Revision ID: c6c1_loyalty_welcome_gift
Revises: c6c0_caja_del_evento
Create Date: 2026-12-19 12:00:00.000000

Cada cliente nuevo recibe `loyalty_settings.welcome_cafecitos` (1 por defecto, 0 lo apaga) como un movimiento
`welcome` en su libro. Un índice único parcial asegura un solo regalo por cliente. No se le da nada retroactivo
a los clientes que ya existían: a esos el regalo se les cargó a mano con un ajuste.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6c1_loyalty_welcome_gift'
down_revision = 'c6c0_caja_del_evento'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('loyalty_settings') as batch:
        batch.add_column(sa.Column('welcome_cafecitos', sa.Integer(), nullable=False, server_default='1'))
    op.create_index('uq_loyalty_movements_welcome_once', 'loyalty_movements', ['customer_id'], unique=True,
                    postgresql_where=sa.text("kind = 'welcome'"), sqlite_where=sa.text("kind = 'welcome'"))


def downgrade():
    op.drop_index('uq_loyalty_movements_welcome_once', table_name='loyalty_movements')
    with op.batch_alter_table('loyalty_settings') as batch:
        batch.drop_column('welcome_cafecitos')
