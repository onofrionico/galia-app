"""Facturación con varias razones sociales: derivación por medio de pago y límite anual por razón social

Revision ID: c6a0_fiscal_multi_emitter
Revises: c5a0_customer_email_signup
Create Date: 2026-12-03 18:00:00.000000

`fiscal_settings` pasa a tener una fila por razón social. La que ya existía (id 1) queda como predeterminada y
se le asignan los comprobantes y tokens de ARCA existentes. La numeración autorizada pasa a ser única por razón
social.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a0_fiscal_multi_emitter'
down_revision = 'c5a0_customer_email_signup'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('fiscal_settings') as batch:
        batch.add_column(sa.Column('alias', sa.String(60), nullable=True))
        batch.add_column(sa.Column('is_default', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column('annual_limit', sa.Numeric(14, 2), nullable=True))
        batch.add_column(sa.Column('limit_warning_pct', sa.Integer(), nullable=False, server_default='80'))
        batch.add_column(sa.Column('limit_alert_level', sa.String(10), nullable=True))
        batch.add_column(sa.Column('limit_alert_period', sa.String(7), nullable=True))
    op.execute('UPDATE fiscal_settings SET is_default = true WHERE id = (SELECT MIN(id) FROM fiscal_settings)')

    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        # La fila 1 se insertó con id explícito: la secuencia no avanzó y la próxima razón social chocaría.
        op.execute("SELECT setval(pg_get_serial_sequence('fiscal_settings', 'id'), "
                   "COALESCE((SELECT MAX(id) FROM fiscal_settings), 0) + 1, false)")

    first = '(SELECT MIN(id) FROM fiscal_settings)'
    with op.batch_alter_table('invoices') as batch:
        batch.add_column(sa.Column('emitter_id', sa.Integer(), nullable=True))
    op.execute(f'UPDATE invoices SET emitter_id = {first}')
    op.drop_index('uq_invoices_authorized_number', table_name='invoices')
    with op.batch_alter_table('invoices') as batch:
        batch.alter_column('emitter_id', existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key('fk_invoices_emitter_id', 'fiscal_settings', ['emitter_id'], ['id'])
    op.create_index('ix_invoices_emitter_date', 'invoices', ['emitter_id', 'voucher_date'])
    op.create_index('uq_invoices_authorized_number', 'invoices',
                    ['emitter_id', 'environment', 'point_of_sale', 'voucher_type', 'number'], unique=True,
                    postgresql_where=sa.text("status = 'authorized'"),
                    sqlite_where=sa.text("status = 'authorized'"))

    with op.batch_alter_table('arca_tokens') as batch:
        batch.add_column(sa.Column('emitter_id', sa.Integer(), nullable=True))
    op.execute(f'UPDATE arca_tokens SET emitter_id = {first}')
    op.execute('DELETE FROM arca_tokens WHERE emitter_id IS NULL')
    with op.batch_alter_table('arca_tokens') as batch:
        batch.drop_constraint('uq_arca_tokens_service_env', type_='unique')
        batch.alter_column('emitter_id', existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key('fk_arca_tokens_emitter_id', 'fiscal_settings', ['emitter_id'], ['id'])
        batch.create_unique_constraint('uq_arca_tokens_emitter_service_env', ['emitter_id', 'service', 'environment'])

    with op.batch_alter_table('payment_methods') as batch:
        batch.add_column(sa.Column('fiscal_emitter_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_payment_methods_fiscal_emitter_id', 'fiscal_settings',
                                 ['fiscal_emitter_id'], ['id'])


def downgrade():
    with op.batch_alter_table('payment_methods') as batch:
        batch.drop_constraint('fk_payment_methods_fiscal_emitter_id', type_='foreignkey')
        batch.drop_column('fiscal_emitter_id')
    # Sin varias razones sociales solo puede quedar un ticket por servicio y entorno.
    op.execute('DELETE FROM arca_tokens WHERE emitter_id <> (SELECT MIN(id) FROM fiscal_settings)')
    with op.batch_alter_table('arca_tokens') as batch:
        batch.drop_constraint('uq_arca_tokens_emitter_service_env', type_='unique')
        batch.drop_constraint('fk_arca_tokens_emitter_id', type_='foreignkey')
        batch.drop_column('emitter_id')
        batch.create_unique_constraint('uq_arca_tokens_service_env', ['service', 'environment'])
    op.drop_index('uq_invoices_authorized_number', table_name='invoices')
    op.drop_index('ix_invoices_emitter_date', table_name='invoices')
    with op.batch_alter_table('invoices') as batch:
        batch.drop_constraint('fk_invoices_emitter_id', type_='foreignkey')
        batch.drop_column('emitter_id')
    op.create_index('uq_invoices_authorized_number', 'invoices',
                    ['environment', 'point_of_sale', 'voucher_type', 'number'], unique=True,
                    postgresql_where=sa.text("status = 'authorized'"),
                    sqlite_where=sa.text("status = 'authorized'"))
    with op.batch_alter_table('fiscal_settings') as batch:
        for column in ('limit_alert_period', 'limit_alert_level', 'limit_warning_pct', 'annual_limit', 'is_active',
                       'is_default', 'alias'):
            batch.drop_column(column)
