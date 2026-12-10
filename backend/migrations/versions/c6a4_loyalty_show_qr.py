"""Fidelización: opción para mostrar u ocultar el QR en "Mis cafecitos"

Revision ID: c6a4_loyalty_show_qr
Revises: c6a3_fiscal_consumer_legend
Create Date: 2026-12-10 12:00:00.000000

Hoy la caja no tiene lector de QR y los empleados buscan al cliente por nombre, teléfono o mail, así que
el QR arranca oculto. Se habilita desde Fidelización > Configuración.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a4_loyalty_show_qr'
down_revision = 'c6a3_fiscal_consumer_legend'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('loyalty_settings') as batch:
        batch.add_column(sa.Column('show_qr', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    with op.batch_alter_table('loyalty_settings') as batch:
        batch.drop_column('show_qr')
