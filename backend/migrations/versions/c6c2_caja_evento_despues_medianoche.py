"""Caja del evento: marcar las ventas de una cena abiertas después de medianoche

Revision ID: c6c2_caja_evento_medianoche
Revises: c6c1_loyalty_welcome_gift
Create Date: 2026-12-21 12:00:00.000000

Hasta ahora la venta del POS se asignaba a la cena por `pos_sales.business_date`, que es el día calendario: una mesa
abierta después de las 0 quedaba fuera de la caja del evento y entraba a los reportes del mes. Ahora cuenta el día
comercial de la apertura (corte a las 6, `event_cash.sale_day`). Esta migración marca las ventas ya cerradas que
la regla vieja dejó afuera, con el mismo criterio que `event_cash.belongs`. Las 6 de la mañana en Argentina son
las 9 UTC (sin horario de verano).
"""
from alembic import op


revision = 'c6c2_caja_evento_medianoche'
down_revision = 'c6c1_loyalty_welcome_gift'
branch_labels = None
depends_on = None


_MATCH = """
    FROM pos_sales ps, dinner_events e
    WHERE s.id = ps.sale_id
      AND ps.status = 'closed' AND ps.is_practice = false
      AND ps.business_date <> e.event_date
      AND ps.opened_at >= e.event_date + time '09:00'
      AND ps.opened_at < e.event_date + interval '1 day' + time '09:00'
      AND (
        EXISTS (SELECT 1 FROM pos_sale_items i JOIN product_variants v ON v.id = i.product_variant_id
                WHERE i.sale_id = ps.id AND i.status <> 'cancelled' AND v.product_id = e.product_id)
        OR EXISTS (SELECT 1 FROM pos_payments p JOIN dinner_reservations r ON r.applied_payment_id = p.id
                   WHERE p.sale_id = ps.id AND p.cancelled_at IS NULL AND r.event_id = e.id)
      )
"""


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != 'postgresql':
        return
    op.execute("UPDATE sales s SET dinner_event_id = e.id" + _MATCH + " AND s.dinner_event_id IS NULL")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != 'postgresql':
        return
    op.execute("UPDATE sales s SET dinner_event_id = NULL" + _MATCH + " AND s.dinner_event_id = e.id")
