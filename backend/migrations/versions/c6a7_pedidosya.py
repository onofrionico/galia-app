"""Pedidos de PedidosYa en el POS

Revision ID: c6a7_pedidosya
Revises: c6a6_dinner_loyalty_invite
Create Date: 2026-12-14 18:00:00.000000

Canal e id externo en las ventas del POS, y las tablas de configuración, mapeo de productos y avisos de PedidosYa.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a7_pedidosya'
down_revision = 'c6a6_dinner_loyalty_invite'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('pos_sales') as batch:
        batch.add_column(sa.Column('channel', sa.String(20), nullable=True))
        batch.add_column(sa.Column('external_id', sa.String(80), nullable=True))
        batch.create_unique_constraint('uq_pos_sales_channel_external', ['channel', 'external_id'])

    op.create_table(
        'pedidosya_settings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('remote_id', sa.String(80), nullable=True),
        sa.Column('webhook_secret', sa.Text(), nullable=True),
        sa.Column('middleware_username', sa.String(120), nullable=True),
        sa.Column('middleware_password', sa.Text(), nullable=True),
        sa.Column('pgp_public_key', sa.Text(), nullable=True),
        sa.Column('pgp_private_key', sa.Text(), nullable=True),
        sa.Column('pgp_created_at', sa.DateTime(), nullable=True),
        sa.Column('operator_user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('online_payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
        sa.Column('cash_payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
    )
    op.create_table(
        'pedidosya_product_maps',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('pedidosya_code', sa.String(120), nullable=False, unique=True),
        sa.Column('pedidosya_name', sa.String(200), nullable=True),
        sa.Column('product_variant_id', sa.Integer(), sa.ForeignKey('product_variants.id'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'pedidosya_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('kind', sa.String(10), nullable=False),
        sa.Column('order_token', sa.String(80), nullable=True),
        sa.Column('status', sa.String(40), nullable=True),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('received_at', sa.DateTime(), nullable=False),
        sa.Column('processed_at', sa.DateTime(), nullable=True),
        sa.Column('sale_id', sa.Integer(), sa.ForeignKey('pos_sales.id'), nullable=True),
        sa.Column('error', sa.String(500), nullable=True),
    )
    op.create_index('ix_pedidosya_events_order_token', 'pedidosya_events', ['order_token'])
    op.create_index('ix_pedidosya_events_sale_id', 'pedidosya_events', ['sale_id'])


def downgrade():
    op.drop_index('ix_pedidosya_events_sale_id', table_name='pedidosya_events')
    op.drop_index('ix_pedidosya_events_order_token', table_name='pedidosya_events')
    op.drop_table('pedidosya_events')
    op.drop_table('pedidosya_product_maps')
    op.drop_table('pedidosya_settings')
    with op.batch_alter_table('pos_sales') as batch:
        batch.drop_constraint('uq_pos_sales_channel_external', type_='unique')
        batch.drop_column('external_id')
        batch.drop_column('channel')
