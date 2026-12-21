# Caja del evento (cena Magnolia)

## Problema

Las ventas de la noche de la cena se proyectan en `sales` como cualquier venta del POS, con la seña incluida en el
total. Así se mezclan con las finanzas mensuales del café (Dashboard, Balance, Ventas, Productos, Análisis horario) y
no hay forma de ver cuánto rindió la cena por separado.

## Qué es una venta de la cena

Una venta cerrada del POS (no de práctica) es de una cena si es del mismo día comercial que la cena (`event_date`) y:

> Día comercial de la venta: el de su apertura (`opened_at`) con el corte de las 6 de la mañana (`event_cash.sale_day`), así una mesa abierta después de medianoche sigue siendo de la cena. No se usa `PosSale.business_date`, que es el día calendario y cambia a las 0 (corrección del 21/12/2026).


- tiene una seña de esa cena aplicada (`dinner_reservations.applied_payment_id`), o
- tiene un ítem no anulado del producto de la cena (`dinner_events.product_id`). Cubre las reservas cargadas a mano
  sin seña.

La venta entera va al evento, aunque la mesa haya pedido algo más.

## Cómo se separa

- `sales.dinner_event_id` marca la fila proyectada (`event_cash.tag`, al cerrar la venta en `projection.project`).
- Al elegir o cambiar el producto de la cena se vuelven a marcar las ventas cerradas de ese día (`event_cash.retag`).
  Así se pueden cobrar las ventas primero y elegir el producto después.
- Los reportes de `routes/reports.py` y `reports_products_compare.py` filtran `Sale.dinner_event_id IS NULL`.
- El listado de ventas (`routes/sales.py`) sigue mostrando todo.
- La caja del día (arqueo) no cambia: lo que se cobra esa noche entra al cajón como siempre y la seña nunca pasa por
  el cajón.

## Caja del evento (Eventos → Caja)

`GET /api/v1/dinner/events/<slug>/cash` (módulo Eventos):

- Producto de la cena en el POS (se elige ahí; se copia a la próxima edición).
- Ventas de la cena: cantidad y total (con las señas aplicadas).
- Cobrado en la noche por medio de pago, sin las señas.
- Señas online: cobradas, aplicadas en el POS, sin aplicar, de canceladas sin devolver y devueltas.
- Total del evento = ventas de la cena + señas sin aplicar + señas de canceladas sin devolver.

## Fuera de alcance

- Gastos del evento (ingredientes, la parte de Magnolia): por ahora el total es de ingresos.
- `vouchers/economics.cost_rate` sigue usando todas las ventas.
