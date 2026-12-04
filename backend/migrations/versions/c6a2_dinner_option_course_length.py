"""Cena Magnolia: ampliar dinner_options.course a 20 caracteres

Revision ID: c6a2_dinner_option_course_length
Revises: c6a1_arca_vouchers
Create Date: 2026-12-04 18:00:00.000000

Los cursos 'infantil_entrada' (16) e 'infantil_postre' (15) no entraban en VARCHAR(12)
y guardar el menú infantil fallaba con error interno (StringDataRightTruncation).
"""
from alembic import op
import sqlalchemy as sa


revision = 'c6a2_dinner_option_course_length'
down_revision = 'c6a1_arca_vouchers'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('dinner_options') as batch:
        batch.alter_column('course', existing_type=sa.String(12), type_=sa.String(20),
                           existing_nullable=False)


def downgrade():
    with op.batch_alter_table('dinner_options') as batch:
        batch.alter_column('course', existing_type=sa.String(20), type_=sa.String(12),
                           existing_nullable=False)
