"""Mis cafecitos: registro con mail (código por correo), cumpleaños y cómo nos conoció

Revision ID: c5a0_customer_email_signup
Revises: c4a0_dinner_editions
Create Date: 2026-12-03 10:00:00.000000

`google_sub` pasa a ser opcional (quien entra con su mail no lo tiene). Los clientes existentes quedan con
`signup_method='google'`.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c5a0_customer_email_signup'
down_revision = 'c4a0_dinner_editions'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('customers') as batch:
        batch.alter_column('google_sub', existing_type=sa.String(255), nullable=True)
        batch.add_column(sa.Column('birth_date', sa.Date(), nullable=True))
        batch.add_column(sa.Column('referral_source', sa.String(30), nullable=True))
        batch.add_column(sa.Column('signup_method', sa.String(10), nullable=False, server_default='google'))

    op.create_table(
        'customer_login_codes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('code_hash', sa.String(64), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_customer_login_codes_email', 'customer_login_codes', ['email'])


def downgrade():
    op.drop_index('ix_customer_login_codes_email', table_name='customer_login_codes')
    op.drop_table('customer_login_codes')
    # Quien se registró con mail no tiene google_sub: se le pone uno de relleno para poder volver a NOT NULL.
    op.execute("UPDATE customers SET google_sub = 'email-' || id WHERE google_sub IS NULL")
    with op.batch_alter_table('customers') as batch:
        batch.drop_column('signup_method')
        batch.drop_column('referral_source')
        batch.drop_column('birth_date')
        batch.alter_column('google_sub', existing_type=sa.String(255), nullable=False)
