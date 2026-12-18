# Gift cards con monto a cargar

## Qué pidió Agustin

Emitir gift cards con diseño y código, como los vouchers, pero **sin monto fijo**: se imprimen deshabilitadas y, cuando se vende una, se le carga el monto que pagó el cliente. Después el cliente la usa en caja hasta ese monto.

## Diferencia con los vouchers

| | Voucher | Gift card |
|---|---|---|
| Monto | Fijo por tanda | Se carga al venderla, por tarjeta |
| Plata | Nadie pagó: es un costo de marketing | El cliente ya pagó al comprarla |
| En la venta | Descuento (`PosDiscount`) | Pago con el medio "Gift card" (`PosPayment`) |
| Usos | Uno | Varios, hasta agotar el saldo |

Por eso la gift card es un **medio de pago**: si fuera un descuento, la venta quedaría con menos ingreso del que realmente entró.

## Modelo

- `gift_card_batches`: tanda (nombre, condiciones, cantidad).
- `gift_cards`: código único (`GIFT-XXXXX-XXXXX`, mismo alfabeto que los vouchers), y al habilitarla: monto cargado, medio con que se cobró, movimiento de caja, vencimiento opcional y nota. También anulación con motivo.
- `gift_card_movements`: libro del saldo. `load` (+monto al venderla), `redeem` (−monto, ligado al `PosPayment`), `redeem_reversal` (+monto al anular ese pago). El saldo es la suma.
- `payment_methods.is_gift_card`: la migración crea el medio "Gift card" (kind `other`, no factura Galia, como los otros medios que no son efectivo; se puede cambiar en POS > Medios de pago).
- Módulo de permisos `GiftCards` (ruta `/gift-cards`), habilitado para admin.

Estado derivado, en este orden: `voided` > `inactive` (sin habilitar) > `expired` > `depleted` (sin saldo) > `active`.

## Flujos

1. **Emitir**: Gift cards > Nueva tanda (nombre, cantidad, condiciones). Se imprimen 8 por A4, con QR y dorso opcional, sin monto. Solo se imprimen las que siguen sin habilitar.
2. **Vender / habilitar**: en el detalle de la tanda (o buscando el código), Habilitar: monto, medio con que pagó el cliente, vencimiento opcional y nota. Si hay una única caja abierta, se registra un ingreso (`CashMovement` `deposit`) con ese medio. En efectivo exige caja abierta; con otro medio y sin caja, no registra movimiento.
3. **Usar en caja**: en Cobrar, medio "Gift card": código, Ver saldo, y el monto propuesto es lo que alcance sin pasar el saldo de la venta. Si no alcanza, el resto se paga con otro medio. No hay vuelto. El pago no va a ninguna caja (`cash_session_id` nulo).
4. **Anular el pago**: devuelve el saldo a la tarjeta (`redeem_reversal`).
5. **Anular la tarjeta**: con motivo. No devuelve plata.

## Caja y cierre

- El ingreso por la venta de la tarjeta suma al esperado de su medio en el cierre (antes solo contaban los pagos de ventas; ahora también los ingresos con un medio que no es efectivo).
- El medio "Gift card" no tiene línea en el cierre ni aparece en "pagos sin caja": no es plata que se cuenta.

## Decisiones tomadas sin preguntar

- Se usa varias veces hasta agotar el saldo; sin vuelto; sin recargas.
- Vencimiento opcional, sin vencimiento por defecto.
- Habilitar es solo para quien tiene el módulo Gift cards (admin). Consultar saldo y cobrar con la tarjeta, cualquiera con POS o Cobrar.

## Pendiente / a definir

- Facturación: hoy el consumo con gift card no lo factura Galia (configurable en el medio). Si se quiere facturar en la venta de la tarjeta o en el consumo, es un cambio aparte.
- Si la tarjeta se vende con QR o Point de Mercado Pago, el cobro no queda conciliado con una venta del POS.
