# Pedidos de PedidosYa directo en el POS de Galia: diseño

**Fecha:** 2026-12-14
**Estado:** **en pausa (18/12/2026).** PedidosYa rechazó el alta: su canal de integración técnica es solo para cuentas corporativas regionales de gran volumen. El código de la fase 1 quedó en main con la integración apagada; no se sigue desarrollando. PedidosYa sigue entrando por Fudo (`2026-11-29-arqueo-ventas-fudo-design.md`). Si se retoma, evaluar un agregador homologado (Deliverect, Sinqro) o una reapertura del programa de PedidosYa.

## Para qué

Galia ya reemplazó al POS de Fudo para todo menos PedidosYa, que sigue conectado a Fudo. Sus ventas se importan a `sales` (`source='fudo'`) y el arqueo las suma con el mapeo de medios de Fudo (`docs/superpowers/specs/2026-11-29-arqueo-ventas-fudo-design.md`). Mientras sea así, hay que seguir pagando y sincronizando Fudo, y el pedido de PedidosYa no pasa por la cocina, el ticket ni la factura de Galia.

El objetivo es que **los pedidos de PedidosYa entren solos al POS de Galia**, como una venta más, para:

- verlos en la caja y mandarlos a cocina sin cargar nada a mano;
- que el arqueo, los reportes por producto, el stock y la facturación los tomen igual que al resto;
- poder **apagar Fudo** (último paso del corte, `2026-10-20-pos-corte-fudo-design.md`).

## Cómo integra PedidosYa un POS propio

PedidosYa (Delivery Hero) ofrece la **POS Integration Middleware** para restaurantes ([integrar.pedidosya.com](https://integrar.pedidosya.com/es/documentation)):

- **Plugin API:** la implementa Galia. El middleware de PedidosYa nos llama por HTTPS.
  - *Order Dispatch* (webhook): llega un pedido nuevo.
  - *Order Status Update* (webhook): llega una cancelación.
- **Middleware API:** la llama Galia, con un token que se saca con *Login*.
  - *Update Order Status*: aceptar, rechazar con motivo, o marcar como retirado.
  - *Mark Order as Prepared*: el pedido está listo para que lo retire el repartidor.
  - *Disponibilidad del local*: GET y POST, para cerrar o abrir el local en la app.
  - *Submit Catalog* (PUT): opcional. Mapea nuestros productos (`remoteCode`) con los de PedidosYa.
  - *Reportes*: IDs de pedidos completados de las últimas 24 horas y su detalle. Sirve para conciliar.
- **Dos flujos:**
  - **Indirecto:** el local acepta en la tablet de PedidosYa y solo los aceptados llegan a Galia. Alcanza con el webhook de Order Dispatch.
  - **Directo:** el pedido llega a Galia y se acepta o rechaza desde el POS. Hay que implementar Update Order Status y los dos webhooks. PedidosYa exige avisar con 24 h los mantenimientos.

### Bloqueante: acceso

No es una API abierta. Antes de escribir código hace falta:

1. Firmar un **NDA** con PedidosYa y que el contacto comercial apruebe el desarrollo.
2. Generar un par de claves PGP y pedir las **credenciales de agregador** con el formulario. Llegan cifradas por mail. La clave se genera desde **Ajustes → PedidosYa** del admin (botón "Generar clave PGP"): la privada queda cifrada en la base y el mail cifrado se pega ahí mismo para descifrarlo, sin instalar nada.
3. Pasar a PedidosYa: nombre y código de la integración, **base URL del plugin con SSL** (el backend de Render), usuario del plugin, cadena, código de local, país, `remoteId` y flujo (Indirecto o Directo).
4. Desarrollar y probar **en staging**, hacer una prueba de punta a punta con ellos y recién ahí pasar a producción.

Esto lo tiene que arrancar el dueño con su contacto de PedidosYa. Mientras tanto se puede dejar hecho el modelo, los fakes y los tests.

**Alternativa sin NDA:** un agregador como Deliverect o Sinqro, que ya está homologado con PedidosYa y nos reenvía los pedidos con su propia API. Es más rápido de habilitar pero tiene costo mensual por local. Se decide si PedidosYa demora el acceso.

## Decisiones

- **Arrancamos con el flujo Indirecto.** El equipo ya acepta en la tablet de PedidosYa; no cambia la operación del día uno y es lo mínimo que exige PedidosYa. El Directo queda como P3.
- **Tipo de venta nuevo `delivery`** en `PosSale.sale_type` (hoy `salon` y `counter`). Sin mesa, con `customer_name` y el código corto del pedido de PedidosYa.
- **Canal en la venta:** columnas nuevas `channel` (`'pedidosya'`, nulo para lo propio) y `external_id` (ID del pedido de PedidosYa), con índice único `(channel, external_id)`. Así un webhook repetido no duplica la venta.
- **Productos:** tabla `pedidosya_product_map` (`pedidosya_code` → `product_variant_id`). Si implementamos Submit Catalog, el `remoteCode` es el `product_variant_id` y la tabla se llena sola.
- **Cobro:** el pedido llega con medio de pago. Se registra como cobro de la venta con dos medios nuevos: "PedidosYa online" (informativo, no suma al cajón) y "PedidosYa efectivo" (suma al efectivo esperado). Es lo mismo que hoy hace el mapeo de Fudo.
- **Precio:** se usa el precio que manda PedidosYa, no el de nuestra carta, y se guarda la diferencia si la hay. La comisión de PedidosYa no se registra en la venta.
- **Los tests no salen a PedidosYa:** cliente con fake en `backend/tests/pedidosya_fakes.py`, como Fudo y ARCA.

## Historias de usuario

### P1: el pedido aceptado aparece solo en la caja y en cocina

Como cajero, quiero que cada pedido de PedidosYa que acepto en la tablet aparezca en el POS, para no cargarlo a mano.

- **Given** un pedido aceptado en la tablet, **When** PedidosYa manda el Order Dispatch, **Then** se crea una venta `delivery` con canal PedidosYa, sus productos confirmados, el nombre del cliente y el código del pedido, y se imprime la comanda en cocina.
- **Given** el mismo pedido llega dos veces, **When** se procesa el segundo, **Then** no se crea otra venta y se responde OK.
- **Given** un producto que no está mapeado, **When** llega el pedido, **Then** la venta se crea igual con un renglón "Sin mapear: <nombre>" a precio de PedidosYa, se avisa en la caja y el admin lo puede mapear después.
- **Given** la caja está cerrada, **When** llega un pedido, **Then** se crea igual y queda en la sesión que se abra después (mismo criterio que las ventas de Fudo).

### P1: el arqueo y los reportes lo cuentan una sola vez

- **Given** un pedido pagado en efectivo, **When** cierro la caja, **Then** suma al efectivo esperado.
- **Given** un pedido pagado online, **When** cierro la caja, **Then** aparece como informativo y no suma al cajón.
- **Given** PedidosYa entra por Galia, **When** se mira Ventas o Ventas por producto, **Then** cada pedido aparece una sola vez. Hasta apagar la sync de Fudo, las ventas de Fudo con `tipo_venta='Delivery'` y medio de PedidosYa se dejan de importar (o se marcan duplicadas) a partir de la fecha de alta.

### P1: cancelaciones

- **Given** un pedido ya creado en Galia, **When** PedidosYa lo cancela (Order Status Update), **Then** la venta se anula con motivo "Cancelado por PedidosYa", se avisa en la caja y, si ya se imprimió en cocina, se imprime una anulación.

### P2: avisar que está listo y cerrar el local

- **Given** un pedido en preparación, **When** el cajero toca "Listo", **Then** Galia llama a Mark Order as Prepared.
- **Given** se cierra la caja o el local está fuera de horario, **When** el admin lo elige, **Then** Galia cierra el local en PedidosYa.

### P2: conciliación diaria

- Un job diario trae los pedidos completados de las últimas 24 h y avisa si alguno no está en Galia (pedido perdido) o si el total no coincide.

### P2: facturación

- Los pedidos se pueden facturar desde Ventas como cualquier otra venta. A definir con el contador si PedidosYa ya factura al cliente final por su lado.

### P3: flujo Directo

- Aceptar o rechazar desde el POS, con auto-aceptado opcional y los motivos de rechazo válidos de PedidosYa.

## Requisitos técnicos

- `POST /api/integrations/pedidosya/orders` y `/orders/<id>/status`: autenticados con el usuario del plugin que configuramos con PedidosYa, solo desde las IPs del middleware (lista por región, configurable). Responden rápido y procesan en la misma transacción.
- Credenciales y URLs en variables de entorno (`PEDIDOSYA_*`) en `render.yaml`, con `sync: false`.
- Interruptor `pedidosya_on` en la configuración, como `fudo_off`, para apagarlo sin deploy.
- Se guarda el payload crudo de cada webhook (tabla `pedidosya_events`) para auditar y reprocesar.
- Una migración, encadenada al head actual.

## Casos borde

- Pedido con modificadores o notas: van como nota del renglón si no hay mapeo de modificador.
- Pedido con descuento de PedidosYa (lo paga PedidosYa o el local): se registra como descuento de la venta con el motivo que viene.
- Webhook fuera de orden (cancelación antes del dispatch): se guarda el evento y se aplica cuando llega el pedido.
- PedidosYa caído o token vencido: se reintenta el login; los webhooks no dependen de nuestro token.
- Práctica (`is_practice`): los pedidos reales nunca entran como práctica.

## Fuera de alcance

- Delivery propio o pedidos desde la carta digital.
- Rappi u otras apps.
- Sincronizar precios o stock hacia PedidosYa (más adelante, con Submit Catalog).

## Qué está hecho (fase 1)

- `pos_sales.channel` y `external_id` (único juntos), tipo de venta `delivery`; tablas `pedidosya_settings`, `pedidosya_product_maps` y `pedidosya_events` (migración `c6a7_pedidosya`).
- Plugin API en `routes/pedidosya.py`, base URL `/api/v1/pedidosya/plugin`:
  - `POST /order/<remoteId>`: crea la venta ya confirmada (comanda a cocina y stock), con el descuento de PedidosYa como descuento de monto, el cobro online o en efectivo según `payment.status` y la cierra. Responde `remoteResponse.remoteOrderId` = token del pedido.
  - `PUT /remoteId/<remoteId>/remoteOrder/<remoteOrderId>/posOrderStatus`: `ORDER_CANCELLED` anula pagos y venta. Si llega antes que el pedido, se aplica cuando el pedido llega.
  - Se verifica el JWT HS512 con el secreto compartido y el claim `service=middleware`. Cada aviso queda en `pedidosya_events` (con el error, si falló).
- Pedidos de prueba (`test: true`) no entran al POS. Productos sin mapear entran con su nombre sobre un producto comodín inactivo ("Producto de PedidosYa sin mapear").
- Proyección a `sales`: `tipo_venta='Delivery'`, `origen='PedidosYa'`.
- Admin, **Ajustes → PedidosYa**: generar la clave PGP, descifrar y guardar la credencial, código de local y secreto, medios de pago, mapeo de productos, interruptor y últimos avisos.
- ⚠️ Los nombres de campos del pedido (`services/pedidosya/parsing.py`) y los paths salen de la documentación pública y de integraciones abiertas: confirmarlos contra el esquema oficial en staging antes de prender en producción.

**Pendiente:** anti-duplicado con la sync de ventas de Fudo al prender, aviso en la caja de pedidos nuevos o sin mapear, "Listo" (Mark Order as Prepared), disponibilidad del local, conciliación diaria y flujo directo.

## Pasos

1. **Dueño:** pedir acceso a PedidosYa (NDA, credenciales de staging). Confirmar si el equipo sigue aceptando en la tablet.
2. Modelo, migración, mapeo de productos y webhook de Order Dispatch con fakes y tests.
3. Cancelaciones, arqueo y anti-duplicado con Fudo.
4. Prueba de punta a punta en staging con PedidosYa.
5. Piloto en producción unos días en paralelo con Fudo; después se apaga la sync de ventas de Fudo.
