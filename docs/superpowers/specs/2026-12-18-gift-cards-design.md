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
- `payment_methods.is_gift_card`: la migración crea el medio "Gift card" (kind `other`, `invoiced_externally`). Ese medio **nunca** se factura: no se puede cambiar en POS > Medios de pago.
- `invoices.gift_card_id`: la factura de la venta de una tarjeta (sin `sale_id`).
- Módulo de permisos `GiftCards` (ruta `/gift-cards`), habilitado para admin.

Estado derivado, en este orden: `voided` > `inactive` (sin habilitar) > `expired` > `depleted` (sin saldo) > `active`.

## Flujos

1. **Emitir**: Gift cards > Nueva tanda (nombre, cantidad, condiciones). Se imprimen 8 por A4, con QR y dorso opcional, sin monto impreso: el diseño sigue al de las tarjetas impresas de Galia: fondo crema con una franja lima abajo (la dirección y @galia.cafe en el frente, "Cafetería & Pastelería" en el dorso), "Este regalo es para vos!" y renglones para escribir a mano "Para", "De", "Vale por $" y "Válido hasta". A la derecha va la taza con la flor lima y las florcitas de la tarjeta impresa (`taza-flor-lima.png`), arriba del QR y el código, con el nombre de la tanda. El dorso lleva el logo sobre crema. Tipografías: Anton para el título, Caveat para "vos!" y Questrial (parecida a la de las tarjetas impresas) para el resto. Solo se imprimen las que siguen sin habilitar. La hoja (`components/giftcards/printLayout.js`) se imprime sin margen de página: cada tarjeta mide 88 x 60 mm y su fondo sigue 3 mm más allá del corte (sangrado), sin bordes ni líneas. Entre los sangrados de dos tarjetas quedan 4 mm en blanco. Las marcas de corte van solo en el margen de la hoja, así se van con el recorte. Hay que imprimirla al 100 % (tamaño real), sin "ajustar a la página".
2. **Vender / habilitar**: en el detalle de la tanda (o buscando el código), Habilitar: monto, medio con que pagó el cliente, vencimiento opcional y nota. Si hay una única caja abierta, se registra un ingreso (`CashMovement` `deposit`) con ese medio. En efectivo exige caja abierta; con otro medio y sin caja, no registra movimiento.
3. **Usar en caja**: en Cobrar, medio "Gift card": código, Ver saldo, y el monto propuesto es lo que alcance sin pasar el saldo de la venta. Si no alcanza, el resto se paga con otro medio. No hay vuelto. El pago no va a ninguna caja (`cash_session_id` nulo).
4. **Anular el pago**: devuelve el saldo a la tarjeta (`redeem_reversal`).
5. **Anular la tarjeta**: con motivo. No devuelve plata.

## Resumen de saldos

Agustin (18/12): "yo emití 100.000 pesos en gift card y me canjearon 40.000 pesos. Me gustaría tener ese dato para saber que todavía hay 60.000 pesos [...] dando vueltas."

- Arriba de la lista de tandas, un resumen de todas (`GET /gift-cards/summary`): vendido (monto y cantidad de tarjetas), canjeado (y % de lo vendido) y saldo pendiente (lo que queda en tarjetas con saldo). El mismo resumen está en el detalle de cada tanda.
- Cierra la cuenta: vendido = canjeado + saldo pendiente + saldo vencido sin usar + saldo de tarjetas anuladas. Los dos últimos se muestran aparte cuando no son cero.
- Canjeado es neto: un consumo anulado vuelve al saldo pendiente.

## Facturación

Agustin (18/12): "La factura puede salir cuando se vende la gift card. [...] Dejémoslo como medio de pago. Que la plata entre al venderla."

- Se factura **al venderla**: una factura sin venta del POS (`invoices.gift_card_id`) con un solo renglón "Gift card GIFT-…" por el monto cargado. Usa el flujo de dos fases de siempre (`invoice_service.issue_without_sale`), así que la lista de facturas, la nota de crédito, verificar y reimprimir funcionan igual.
- Solo hace falta si se cobró con un medio que factura Galia (efectivo). Si se cobró con un medio que factura otro sistema (débito, Mercado Pago), la tarjeta queda como "La factura otro sistema".
- Al habilitar una tarjeta que hay que facturar, se abre el modal de factura. Si se cierra, queda el botón Facturar en el detalle de la tanda.
- Una tarjeta se factura una sola vez; con una nota de crédito autorizada se puede volver a facturar.
- El **consumo** con el medio Gift card no se factura nunca (`fiscal.settings.external_method_ids` lo trata como facturado por otro sistema), para no facturar dos veces. En una venta mixta se factura solo lo pagado con los otros medios.
- Los reportes de ventas siguen contando el consumo (vista de gestión). La factura queda en la fecha de la venta de la tarjeta.

## Caja y cierre

- El ingreso por la venta de la tarjeta suma al esperado de su medio en el cierre (antes solo contaban los pagos de ventas; ahora también los ingresos con un medio que no es efectivo).
- El medio "Gift card" no tiene línea en el cierre ni aparece en "pagos sin caja": no es plata que se cuenta.

## Decisiones tomadas sin preguntar

- Se usa varias veces hasta agotar el saldo; sin vuelto; sin recargas.
- Vencimiento opcional, sin vencimiento por defecto.
- Habilitar es solo para quien tiene el módulo Gift cards (admin). Consultar saldo y cobrar con la tarjeta, cualquiera con POS o Cobrar.

## Pendiente / a definir

- Si la tarjeta se vende con QR o Point de Mercado Pago, el cobro no queda conciliado con una venta del POS.
