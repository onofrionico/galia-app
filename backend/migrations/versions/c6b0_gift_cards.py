"""Gift cards: tandas, tarjetas con código, libro de movimientos del saldo, medio de pago Gift card y módulo

Revision ID: c6b0_gift_cards
Revises: c6a8_dinner_manual_reservations
Create Date: 2026-12-18 10:00:00.000000

"""
from datetime import datetime

from alembic import op
import sqlalchemy as sa


revision = 'c6b0_gift_cards'
down_revision = 'c6a8_dinner_manual_reservations'
branch_labels = None
depends_on = None

MODULE = ('GiftCards', 'Gift cards', 'Gift cards con saldo a cargar al venderlas', '/gift-cards')
METHOD_NAME = 'Gift card'


def upgrade():
    op.create_table(
        'gift_card_batches',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('terms', sa.Text(), nullable=True),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        'gift_cards',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('batch_id', sa.Integer(), sa.ForeignKey('gift_card_batches.id'), nullable=False),
        sa.Column('code', sa.String(20), nullable=False),
        sa.Column('activated_at', sa.DateTime(), nullable=True),
        sa.Column('activated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('initial_amount', sa.Numeric(12, 2), nullable=True),
        sa.Column('payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
        sa.Column('cash_movement_id', sa.Integer(), sa.ForeignKey('cash_movements.id'), nullable=True),
        sa.Column('expires_at', sa.Date(), nullable=True),
        sa.Column('note', sa.String(255), nullable=True),
        sa.Column('voided_at', sa.DateTime(), nullable=True),
        sa.Column('voided_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('void_reason', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_gift_cards_batch_id', 'gift_cards', ['batch_id'])
    op.create_index('ix_gift_cards_code', 'gift_cards', ['code'], unique=True)
    op.create_table(
        'gift_card_movements',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('gift_card_id', sa.Integer(), sa.ForeignKey('gift_cards.id'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('pos_payment_id', sa.Integer(), sa.ForeignKey('pos_payments.id'), nullable=True),
        sa.Column('pos_sale_id', sa.Integer(), sa.ForeignKey('pos_sales.id'), nullable=True),
        sa.Column('reversal_of_id', sa.Integer(), sa.ForeignKey('gift_card_movements.id'), nullable=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_gift_card_movements_gift_card_id', 'gift_card_movements', ['gift_card_id'])
    op.create_index('ix_gift_card_movements_pos_payment_id', 'gift_card_movements', ['pos_payment_id'])
    op.create_index('ix_gift_card_movements_pos_sale_id', 'gift_card_movements', ['pos_sale_id'])

    with op.batch_alter_table('payment_methods') as batch:
        batch.add_column(sa.Column('is_gift_card', sa.Boolean(), nullable=False, server_default=sa.false()))

    # La gift card se factura al venderla (no es una venta del POS): la factura apunta a la tarjeta.
    with op.batch_alter_table('invoices') as batch:
        batch.add_column(sa.Column('gift_card_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_invoices_gift_card_id', 'gift_cards', ['gift_card_id'], ['id'])
        batch.create_index('ix_invoices_gift_card_id', ['gift_card_id'])

    bind = op.get_bind()
    position = bind.execute(sa.text('SELECT COALESCE(MAX(position), 0) + 1 FROM payment_methods')).scalar()
    exists = bind.execute(sa.text('SELECT id FROM payment_methods WHERE name = :n'), {'n': METHOD_NAME}).scalar()
    if exists is not None:  # ya había un medio con ese nombre (a mano o de un downgrade): pasa a ser el de gift cards
        bind.execute(sa.text('UPDATE payment_methods SET is_gift_card = :t, is_active = :t, invoiced_externally = :t WHERE id = :i'),
                     {'t': True, 'i': exists})
    else:
        methods = sa.table('payment_methods', sa.column('name', sa.String), sa.column('kind', sa.String),
                           sa.column('position', sa.Integer), sa.column('is_active', sa.Boolean),
                           sa.column('invoiced_externally', sa.Boolean), sa.column('is_mercadopago', sa.Boolean),
                           sa.column('is_gift_card', sa.Boolean))
        # Como los demás medios que no son efectivo, arranca sin facturarse en Galia; se cambia en la configuración.
        op.bulk_insert(methods, [{'name': METHOD_NAME, 'kind': 'other', 'position': position, 'is_active': True,
                                  'invoiced_externally': True, 'is_mercadopago': False, 'is_gift_card': True}])

    now = datetime.utcnow()
    name, display, description, route = MODULE
    modules = sa.table('modules', sa.column('name', sa.String), sa.column('display_name', sa.String),
                       sa.column('description', sa.Text), sa.column('icon', sa.String),
                       sa.column('category', sa.String), sa.column('route', sa.String),
                       sa.column('is_active', sa.Boolean), sa.column('created_at', sa.DateTime),
                       sa.column('updated_at', sa.DateTime))
    op.bulk_insert(modules, [{'name': name, 'display_name': display, 'description': description, 'icon': None,
                              'category': 'Operations', 'route': route, 'is_active': True, 'created_at': now,
                              'updated_at': now}])
    module_id = bind.execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': name}).scalar()
    role_permissions = sa.table('role_permissions', sa.column('role', sa.String), sa.column('module_id', sa.Integer),
                                sa.column('is_granted', sa.Boolean), sa.column('created_at', sa.DateTime),
                                sa.column('updated_at', sa.DateTime))
    op.bulk_insert(role_permissions, [
        {'role': 'admin', 'module_id': module_id, 'is_granted': True, 'created_at': now, 'updated_at': now},
        {'role': 'employee', 'module_id': module_id, 'is_granted': False, 'created_at': now, 'updated_at': now},
    ])


def downgrade():
    bind = op.get_bind()
    module_id = bind.execute(sa.text('SELECT id FROM modules WHERE name = :n'), {'n': MODULE[0]}).scalar()
    if module_id is not None:
        bind.execute(sa.text('DELETE FROM user_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM role_permissions WHERE module_id = :m'), {'m': module_id})
        bind.execute(sa.text('DELETE FROM modules WHERE id = :m'), {'m': module_id})
    with op.batch_alter_table('invoices') as batch:
        batch.drop_index('ix_invoices_gift_card_id')
        batch.drop_constraint('fk_invoices_gift_card_id', type_='foreignkey')
        batch.drop_column('gift_card_id')
    op.drop_table('gift_card_movements')
    op.drop_table('gift_cards')
    op.drop_table('gift_card_batches')
    # El medio "Gift card" no se borra (puede tener pagos, conteos de caja o movimientos): queda desactivado.
    bind.execute(sa.text('UPDATE payment_methods SET is_active = :f WHERE is_gift_card = :t'), {'f': False, 't': True})
    with op.batch_alter_table('payment_methods') as batch:
        batch.drop_column('is_gift_card')
