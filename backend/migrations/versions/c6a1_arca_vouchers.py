"""Comprobantes de ARCA (fuente de verdad de lo facturado): avance de la sincronización e importaciones de
"Mis Comprobantes"

Revision ID: c6a1_arca_vouchers
Revises: c6a0_fiscal_multi_emitter
Create Date: 2026-12-04 10:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a1_arca_vouchers'
down_revision = 'c6a0_fiscal_multi_emitter'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'arca_vouchers',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('emitter_id', sa.Integer(), sa.ForeignKey('fiscal_settings.id'), nullable=False),
        sa.Column('environment', sa.String(15), nullable=False),
        sa.Column('point_of_sale', sa.Integer(), nullable=False),
        sa.Column('voucher_type', sa.Integer(), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('voucher_date', sa.Date(), nullable=False),
        sa.Column('total', sa.Numeric(14, 2), nullable=False),
        sa.Column('doc_type', sa.Integer(), nullable=True),
        sa.Column('doc_number', sa.String(20), nullable=True),
        sa.Column('cae', sa.String(20), nullable=True),
        sa.Column('from_galia', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('loaded_from', sa.String(10), nullable=False, server_default='ws'),
        sa.Column('fetched_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('emitter_id', 'environment', 'point_of_sale', 'voucher_type', 'number',
                            name='uq_arca_vouchers_number'),
    )
    op.create_index('ix_arca_vouchers_emitter_date', 'arca_vouchers', ['emitter_id', 'environment', 'voucher_date'])
    op.create_table(
        'arca_sync_cursors',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('emitter_id', sa.Integer(), sa.ForeignKey('fiscal_settings.id'), nullable=False),
        sa.Column('environment', sa.String(15), nullable=False),
        sa.Column('point_of_sale', sa.Integer(), nullable=False),
        sa.Column('voucher_type', sa.Integer(), nullable=False),
        sa.Column('synced_number', sa.Integer(), nullable=False),
        sa.Column('last_number', sa.Integer(), nullable=False),
        sa.Column('since', sa.Date(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('emitter_id', 'environment', 'point_of_sale', 'voucher_type', name='uq_arca_sync_cursors'),
    )
    op.create_table(
        'arca_imports',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('emitter_id', sa.Integer(), sa.ForeignKey('fiscal_settings.id'), nullable=False),
        sa.Column('filename', sa.String(200), nullable=True),
        sa.Column('date_from', sa.Date(), nullable=True),
        sa.Column('date_to', sa.Date(), nullable=True),
        sa.Column('rows', sa.Integer(), nullable=False),
        sa.Column('inserted', sa.Integer(), nullable=False),
        sa.Column('updated', sa.Integer(), nullable=False),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_arca_imports_emitter_id', 'arca_imports', ['emitter_id'])
    with op.batch_alter_table('fiscal_settings') as batch:
        batch.add_column(sa.Column('arca_synced_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('arca_sync_error', sa.String(500), nullable=True))


def downgrade():
    with op.batch_alter_table('fiscal_settings') as batch:
        batch.drop_column('arca_sync_error')
        batch.drop_column('arca_synced_at')
    op.drop_index('ix_arca_imports_emitter_id', table_name='arca_imports')
    op.drop_table('arca_imports')
    op.drop_table('arca_sync_cursors')
    op.drop_index('ix_arca_vouchers_emitter_date', table_name='arca_vouchers')
    op.drop_table('arca_vouchers')
