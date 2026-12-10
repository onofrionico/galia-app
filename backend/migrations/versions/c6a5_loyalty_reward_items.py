"""Fidelización: un premio puede entregar varios productos o categorías enteras

Revision ID: c6a5_loyalty_reward_items
Revises: c6a4_cash_movement_pay_method
Create Date: 2026-12-10 18:30:00.000000

Antes cada premio entregaba una sola variante (`loyalty_rewards.product_variant_id`). Ahora tiene dos listas:
variantes sueltas (`loyalty_reward_variants`) y categorías enteras (`loyalty_reward_categories`). En la caja
se elige cuál entregar. Los premios existentes pasan a tener su variante como única opción.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a5_loyalty_reward_items'
down_revision = 'c6a4_cash_movement_pay_method'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'loyalty_reward_variants',
        sa.Column('reward_id', sa.Integer(), sa.ForeignKey('loyalty_rewards.id', ondelete='CASCADE'),
                  primary_key=True),
        sa.Column('product_variant_id', sa.Integer(), sa.ForeignKey('product_variants.id', ondelete='CASCADE'),
                  primary_key=True),
    )
    op.create_table(
        'loyalty_reward_categories',
        sa.Column('reward_id', sa.Integer(), sa.ForeignKey('loyalty_rewards.id', ondelete='CASCADE'),
                  primary_key=True),
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('product_categories.id', ondelete='CASCADE'),
                  primary_key=True),
    )
    op.execute('INSERT INTO loyalty_reward_variants (reward_id, product_variant_id) '
               'SELECT id, product_variant_id FROM loyalty_rewards WHERE product_variant_id IS NOT NULL')
    with op.batch_alter_table('loyalty_rewards') as batch:
        batch.drop_column('product_variant_id')


def downgrade():
    with op.batch_alter_table('loyalty_rewards') as batch:
        batch.add_column(sa.Column('product_variant_id', sa.Integer(), nullable=True))
    # Vuelve a una sola variante: la primera suelta o, si solo tenía categorías, la primera de esas categorías.
    op.execute('UPDATE loyalty_rewards r SET product_variant_id = ('
               'SELECT MIN(rv.product_variant_id) FROM loyalty_reward_variants rv WHERE rv.reward_id = r.id)')
    op.execute('UPDATE loyalty_rewards r SET product_variant_id = ('
               'SELECT MIN(v.id) FROM loyalty_reward_categories rc '
               'JOIN products p ON p.category_id = rc.category_id '
               'JOIN product_variants v ON v.product_id = p.id WHERE rc.reward_id = r.id) '
               'WHERE r.product_variant_id IS NULL')
    op.execute('DELETE FROM loyalty_rewards WHERE product_variant_id IS NULL '
               'AND id NOT IN (SELECT reward_id FROM loyalty_movements WHERE reward_id IS NOT NULL) '
               'AND id NOT IN (SELECT reward_id FROM pos_sale_items WHERE reward_id IS NOT NULL)')
    op.drop_table('loyalty_reward_categories')
    op.drop_table('loyalty_reward_variants')
    with op.batch_alter_table('loyalty_rewards') as batch:
        batch.create_foreign_key('fk_loyalty_rewards_product_variant_id', 'product_variants',
                                 ['product_variant_id'], ['id'])
