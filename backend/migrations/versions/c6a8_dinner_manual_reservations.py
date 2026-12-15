"""Reservas de la cena cargadas a mano desde Galia (WhatsApp, teléfono, en persona)

Revision ID: c6a8_dinner_manual_reservations
Revises: c6a7_pedidosya
Create Date: 2026-12-15 12:00:00.000000

Agrega de dónde vino la reserva (`web` o `manual`), quién la cargó y una nota interna. El mail pasa a ser
opcional, y el teléfono también: en las cargadas a mano solo el nombre es obligatorio.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a8_dinner_manual_reservations'
down_revision = 'c6a7_pedidosya'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.add_column(sa.Column('source', sa.String(length=20), nullable=False, server_default='web'))
        batch.add_column(sa.Column('created_by', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('notes', sa.String(length=255), nullable=True))
        batch.create_foreign_key('fk_dinner_reservations_created_by', 'users', ['created_by'], ['id'])
        batch.alter_column('email', existing_type=sa.String(length=255), nullable=True)
        batch.alter_column('phone', existing_type=sa.String(length=20), nullable=True)


def downgrade():
    # Las reservas sin mail o sin teléfono quedan con el dato vacío para poder volver a NOT NULL.
    op.execute("UPDATE dinner_reservations SET email = '' WHERE email IS NULL")
    op.execute("UPDATE dinner_reservations SET phone = '' WHERE phone IS NULL")
    with op.batch_alter_table('dinner_reservations') as batch:
        batch.alter_column('phone', existing_type=sa.String(length=20), nullable=False)
        batch.alter_column('email', existing_type=sa.String(length=255), nullable=False)
        batch.drop_constraint('fk_dinner_reservations_created_by', type_='foreignkey')
        batch.drop_column('notes')
        batch.drop_column('created_by')
        batch.drop_column('source')
