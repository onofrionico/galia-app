"""Cena Magnolia: menú infantil completo (entrada y postre propios)

Revision ID: c6a0_dinner_kids_full_menu
Revises: c5a0_customer_email_signup
Create Date: 2026-12-04 12:00:00.000000

Agrega dessert_option_id en dinner_guests para que los niños (y en el futuro los adultos)
puedan elegir postre. starter_option_id ya existía y se reutiliza para la entrada infantil.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a0_dinner_kids_full_menu'
down_revision = 'c5a0_customer_email_signup'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_guests') as batch:
        batch.add_column(sa.Column('dessert_option_id', sa.Integer(),
                                   sa.ForeignKey('dinner_options.id'), nullable=True))


def downgrade():
    with op.batch_alter_table('dinner_guests') as batch:
        batch.drop_column('dessert_option_id')
