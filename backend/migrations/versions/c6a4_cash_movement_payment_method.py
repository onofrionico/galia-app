"""Medio de pago de los gastos de caja

Revision ID: c6a4_cash_movement_payment_method
Revises: c6a3_fiscal_consumer_legend
Create Date: 2026-12-09 15:00:00.000000

Un gasto anotado desde el POS puede pagarse con otro medio que no sea efectivo (transferencia, tarjeta): en ese
caso queda en la caja pero no descuenta del efectivo esperado. Los movimientos existentes quedan sin medio
(= efectivo).
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a4_cash_movement_payment_method'
down_revision = 'c6a3_fiscal_consumer_legend'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('cash_movements') as batch:
        batch.add_column(sa.Column('payment_method_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_cash_movements_payment_method', 'payment_methods', ['payment_method_id'],
                                 ['id'])


def downgrade():
    with op.batch_alter_table('cash_movements') as batch:
        batch.drop_constraint('fk_cash_movements_payment_method', type_='foreignkey')
        batch.drop_column('payment_method_id')
