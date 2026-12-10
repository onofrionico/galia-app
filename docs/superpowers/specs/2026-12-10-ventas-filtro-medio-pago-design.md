# Ventas: filtro por medio de pago

Pantalla: admin → Finanzas → Ventas (`frontend/src/pages/Sales.jsx`, `GET /api/v1/sales`).

## Historias de usuario

**P1. Filtrar ventas por medio de pago.** Como admin quiero elegir un medio de pago en los Filtros de Ventas
para ver solo las ventas cobradas con ese medio.

- Given una venta del POS cobrada en efectivo y otra cobrada con efectivo y débito,
  When filtro por "Efectivo", Then veo las dos.
- Given las mismas ventas, When filtro por "Débito", Then veo solo la mixta.
- Given una venta de Fudo con pagos en efectivo y tarjeta, When filtro por cualquiera de los dos, Then aparece.
- Given una venta cargada a mano o importada por CSV con "Efectivo", When filtro por "Efectivo", Then aparece.

**P2. Ver solo las ventas mixtas.** When elijo "Mixto (varios medios)", Then veo solo las ventas pagadas con más de un medio.

## Requisitos

- Criterio: una venta entra si **alguno** de sus pagos vigentes usó ese medio (no hace falta que sea el único).
  - Ventas del POS: pagos no anulados de `pos_payments` (ligados por `sales.id_origen`).
  - Ventas de Fudo: `sale_payments`.
  - Ventas manuales o de CSV: `sales.medio_pago`.
- Las opciones del filtro salen de `GET /api/v1/sales/filters` (`medios_pago`): los medios de las ventas y de
  cada pago, en orden alfabético, con "Mixto" al final si existe.
- El filtro se combina con los demás (fechas, estado, tipo, origen, facturación) y cuenta en el aviso "Activos".

## Casos borde

- Un pago anulado en el POS no hace que la venta aparezca con ese medio.
- Ventas viejas de Fudo sin `sale_payments`: se filtran por `sales.medio_pago`; si son mixtas, solo aparecen con "Mixto".
- Las estadísticas de arriba y la exportación siguen dependiendo solo de las fechas (igual que el filtro de Facturación).
