# Cambiar el medio de pago de una venta cerrada del POS

## Pedido

Agustin (24/12/2026): desde Ventas quiso cambiar el medio de pago de una venta y la app respondió "Las ventas del POS se modifican desde el POS", pero en el POS no había forma de hacerlo.

## Qué pasaba

- `PUT /sales/<id>` rechaza las ventas del POS (`source='galia'`) con 409, a propósito: la fila de `sales` es una proyección de la venta del POS.
- En el POS, una venta cerrada solo mostraba Facturar e Imprimir ticket. Anular un pago existía en el backend (y en `saleActions.cancelPayment`), pero el único botón estaba dentro del modal de Cobrar, que no se abre con la venta cerrada.

## Decisión

- **POS > Ventas > venta cerrada > "Cambiar medio de pago"** (permiso Anular, igual que anular un pago). Se elige el pago y el medio nuevo.
- Backend: `POST /api/v1/pos/payments/<id>/method` `{payment_method_id}` (`payment_service.change_payment_method`). En una sola transacción anula el pago (motivo "Cambio de medio de pago") y crea otro por el mismo monto con el medio nuevo. La venta **no se reabre**: no cambia el total, ni los cafecitos, ni la caja del evento, ni la fecha.
- Caja: la anulación y el pago nuevo van a la **caja abierta**, igual que anular y volver a cobrar. Si el cobro fue en la misma caja, el esperado pasa de un medio al otro. Una caja ya cerrada no se toca.
- La fila de `sales` actualiza `medio_pago` (`projection.refresh_payment_method`), con 'Mixto' si quedan varios medios.
- Queda en el historial de la venta como "Cambió el medio de pago" (`payment_method_changed`, con medio anterior y nuevo).
- No se puede: pagos facturados (antes, nota de crédito), señas de reserva, gift cards (origen o destino), cobros reales de Mercado Pago (`mp_payment_id`: se anulan con devolución), ventas en cobro (ahí se anula el pago desde Cobrar).
- En Ventas (admin), el lápiz de una venta del POS abre la venta en POS > Ventas en vez del formulario.
