# Ventas de Fudo (PedidosYa) en el arqueo de caja — diseño

Fecha: 2026-11-29 · Rama: `feature/arqueo-ventas-fudo`

## Por qué

En Galia Café todo se cobra con el POS de Galia salvo PedidosYa, que sigue conectado a Fudo; sus ventas se importan a la tabla `sales` (`source='fudo'`). El arqueo de caja (`cash_service.expected_lines` / `session_summary`) solo mira los pagos del POS (`PosPayment`), así que hoy:

- no muestra todo lo vendido en el turno (falta PedidosYa), y
- el efectivo de "Efectivo Pedidos Ya" entra al cajón pero no está en el esperado, y al contar sobra plata.

El usuario quiere **tener todo lo vendido en el turno** en el arqueo, y que **el efectivo de PedidosYa entre al cajón** (sume al esperado).

Datos de producción (15–27/11, solo lectura): PedidosYa llega como `tipo_venta='Delivery'` con `medio_pago` "Online Pedidos Ya" (6 ventas, $134.850) o "Efectivo Pedidos Ya" (3, $42.500). Otros medios de Fudo: Efectivo, Mercado pago, Getnetsantander, Cuenta dni, Mixto, y ventas con medio vacío y total 0.

## Objetivos

1. Cada venta de Fudo cerrada queda **asignada a una caja** (sesión de arqueo), igual que los pagos del POS: la que estaba abierta a la hora de cierre de la venta.
2. El arqueo suma esas ventas **según cómo se configure cada medio de pago de Fudo**: a un medio de Galia (entra al esperado de ese medio) o solo informativo.
3. Se ve un bloque **"Ventas por Fudo"** (por medio) en la caja abierta, en el cierre y en el detalle de arqueos cerrados, y un **total vendido en el turno** (Galia + Fudo).
4. Antes de cerrar, el arqueo **trae de Fudo** las ventas del turno, para que el cierre no dependa de que alguien haya sincronizado a mano.

## No objetivos

- No se cambia cómo se cobra PedidosYa ni se integra la API de PedidosYa.
- No se toca el reporte de ventas ni el de producción.
- No se agrega un cron de sincronización de ventas (puede venir después).

## Anti-objetivos (sería un fracaso aunque funcione)

- **Un arqueo cerrado cambia solo** porque llegó tarde una venta de Fudo.
- **Contar dos veces**: las ventas del POS de Galia también están en `sales` (`source='galia'`, ver `services/pos/projection.py`); solo se toman las de `source='fudo'`.
- **Que no se pueda cerrar la caja** porque Fudo no responde.
- Reglas de medios de pago fijas en el código.

## Enfoques considerados

- **A. Calcular al vuelo** por rango horario (apertura → cierre). Simple, sin migración, pero un arqueo cerrado cambia cuando llega una venta tarde. Descartado por el primer anti-objetivo.
- **B. Asignar cada venta de Fudo a su caja** (elegido por el usuario). Columna `cash_session_id` en `sales`, mismo patrón que `PosPayment.cash_session_id` y la apertura con hora anterior (#66). Un arqueo cerrado queda fijo; las ventas que llegan sin caja abierta quedan "sin caja" y las toma una apertura con hora anterior. Costo: una migración.
- **C. Cargar a mano** el efectivo de PedidosYa como "Ingreso". Sin código, pero propenso a olvidos y no muestra lo online. Descartado.

## Diseño

### Datos (una migración, sobre la cabeza actual `b9b0_cash_backdated_open`)

- `sales.cash_session_id` (FK `cash_sessions.id`, nullable, indexado). Solo se usa en `source='fudo'`.
- Tabla `sale_payments` (detalle de pagos de ventas de Fudo): `id`, `sale_id` (FK, cascade), `method_name` (texto tal cual Fudo), `amount` (Numeric 12,2). Hace falta porque hoy una venta con dos medios queda solo como "Mixto" sin montos. La importación la llena con los pagos no cancelados de Fudo (atributo de monto del `payment`; verificar el nombre con `scripts/inspect_fudo_sales.py`). Si una venta no trae pagos con monto, se usa una sola fila con `medio_pago` y `total`.
- Tabla `fudo_payment_method_maps`: `id`, `fudo_name` (único), `payment_method_id` (FK `payment_methods`, nullable: null = solo informativo), `updated_by`, `updated_at`. Más un historial de cambios (`fudo_payment_method_map_events`: quién, cuándo, valor anterior y nuevo), como pide la regla de "cambios de configuración con historial".
- Migración idempotente: no reescribe ventas viejas. No se asignan retroactivamente ventas de Fudo a arqueos ya cerrados.

### Asignación a caja

- Se asigna **solo a una sesión abierta** (`status='open'`, no de práctica) con `opened_at <= cerrada`. Nunca a una sesión cerrada: así un arqueo cerrado no cambia (anti-objetivo 1).
- La asignación corre en **todos los caminos de la importación**: venta nueva, venta existente con `update_existing` y venta existente "skipped" (si todavía no tiene caja ni `sale_payments`, se completan). Así entran también las ventas importadas antes del deploy.
- Una venta asignada a una sesión **cerrada** no se toca más. Mientras la sesión sigue **abierta**, la sincronización de la caja la actualiza: si en Fudo se canceló, se marca `Cancelada` y se le quita la caja; si cambiaron sus pagos, se reescriben sus `sale_payments`.
- **Ventas tardías:** una venta que se cerró en Fudo antes del cierre de caja pero llegó después queda **sin caja**. Se listan junto a los "Pagos sin caja" que ya existen (`unassigned_payments`), con su medio y monto, para que el admin las vea. Las toma una apertura con hora anterior. La sincronización automática al abrir el cierre hace que este caso sea raro.
- **Apertura con hora anterior** (`_take_unassigned` de #66): además de los pagos del POS, toma las ventas de Fudo sin caja con `cerrada >= opened_at`.
- No se asignan las ventas canceladas ni las que tienen **suma de pagos** 0 (en prod hay ventas de Fudo sin medio y con total 0).
- Si hay varias cajas abiertas a la vez, se asigna a la de la caja de Galia configurada como destino de Fudo (ver Configuración); por defecto, la primera por `position`.
- Fechas: `_datetime` del parseo devuelve fechas con zona; `opened_at`/`closed_at` se guardan en UTC sin zona. Todo se compara pasado a **UTC sin zona**.

### Sincronización al cerrar

- Nuevo endpoint con permiso de caja (no admin): `POST /api/v1/pos/cash/sessions/<id>/fudo-sync`, solo para sesiones abiertas. Trae de Fudo **de forma sincrónica** las ventas cerradas **y canceladas** (`states=('CLOSED','CANCELED')`) creadas desde `opened_at − 12 h` hasta ahora (el margen cubre ventas abiertas antes de la apertura), las aplica y asigna. Devuelve cuántas trajo y la hora.
- Respeta el interruptor `fudo_off` (hoy en prod está en `false`): con Fudo apagado no trae nada y el arqueo avisa "Fudo está apagado". Si algún día se apaga Fudo mientras PedidosYa siga ahí, hay que revisar esto.
- Se llama solo al abrir el modal de cierre, y con un botón "Actualizar Fudo" en la pantalla de la caja. Mientras corre, el modal muestra "Trayendo ventas de Fudo…".
- Si Fudo falla, tarda más de ~15 s o está apagado (`cutover.fudo_off()`), el cierre sigue igual con un aviso: "No se pudieron traer las ventas de Fudo (última actualización hh:mm)". Nunca bloquea el cierre.
- Se guarda la hora de la última sincronización exitosa por sesión (columna `fudo_synced_at` en `cash_sessions`) para el aviso "Fudo actualizado a las hh:mm".

### Cálculo del arqueo

- `expected_lines`: a lo cobrado por cada medio de Galia se suman los `sale_payments` de las ventas de Fudo asignadas a la sesión, cuyo `method_name` esté mapeado a ese medio. Así "Efectivo Pedidos Ya" → Efectivo suma al **efectivo esperado** y entra en la diferencia del cierre.
- `session_summary` calcula `cash.expected` por su cuenta (no sale de `expected_lines`): lo de Fudo hay que sumarlo **en los dos lugares**, con una sola función compartida para no desfasarlos.
- Manda la **suma de los pagos** de Fudo (lo que entra al cajón), no el `total` de la venta. Si no coinciden, se muestra igual y el total del turno usa los pagos.
- `session_summary` agrega:
  - `fudo`: lista por `method_name` con `count`, `amount` y a qué medio de Galia se suma (o "informativo"),
  - `fudo_total`, `turn_total` (Galia + Fudo) y `fudo_synced_at`,
  - `fudo_unmapped`: nombres de medios sin configurar.
- El cierre (`CashSessionCount`) guarda el esperado ya con lo de Fudo. Como solo se asigna a sesiones abiertas, después del cierre ninguna venta de Fudo entra a esa sesión y el arqueo cerrado no cambia.
- **Reapertura** (`reopen_session`): las ventas de Fudo asignadas se quedan en la sesión.

### Configuración

- En la Configuración del POS, sección "Medios de pago de Fudo": una fila por cada `medio_pago` distinto visto en ventas de Fudo, con un selector "Se suma a: [Efectivo | Débito | MercadoPago | … | Solo informativo]", más "Caja de Galia que recibe las ventas de Fudo".
- Hoy no hay un permiso de "administrar configuración del POS": `pos_config.py` usa `module_required('POS')`, el mismo de la caja. Se crea un **permiso nuevo `POSFudoMap`**, asignado al principio solo al admin (como cada módulo nuevo de la app). Cada cambio queda en el historial.
- Un medio nuevo de Fudo sin configurar cuenta como **informativo** y aparece con un aviso en el arqueo ("Hay medios de Fudo sin configurar: …") para que el admin lo configure.
- Valores iniciales sugeridos (los carga la migración solo si la tabla está vacía; el admin los puede cambiar): "Efectivo Pedidos Ya" → Efectivo, "Online Pedidos Ya" → informativo, "Efectivo" → Efectivo, "Mercado pago" → MercadoPago, "Getnetsantander" → Débito, "Cuenta dni" → informativo. Si el medio de Galia no existe con ese nombre, queda informativo.

### Pantallas

```
Caja principal — abierta 08:00
┌ Efectivo ───────────────┐  ┌ Débito ─────┐
│ Fondo inicial  $ 7.000  │  │ $ 50.000    │
│ Ventas Galia   $ 28.900 │  └─────────────┘
│ Fudo           $ 12.500 │
│ Gastos         - $ 500  │
│ Esperado       $ 47.900 │
└─────────────────────────┘
Ventas por Fudo · actualizado 19:42  [Actualizar Fudo]
  Efectivo Pedidos Ya   2   $ 12.500   → Efectivo
  Online Pedidos Ya     3   $ 61.200   informativo
Total vendido en el turno: $ 152.600
```

- Igual bloque (solo lectura, sin botón) en `CashSessionDetail.jsx` para arqueos cerrados.
- En el modal de cierre, el esperado de cada medio ya incluye lo de Fudo, y se muestra la hora de actualización o el aviso de error.

## Lo que queda a criterio del que construye

- Nombre exacto del atributo de monto del `payment` de Fudo (verificarlo contra la API).
- Manejo de zonas horarias: `cerrada` se guarda como la devuelve el parseo (comparar con `opened_at`/`closed_at` en la misma convención; agregar un test con una venta cerca de la medianoche).
- Timeout y reintentos de la llamada sincrónica a Fudo.
- Si conviene backfill de `sale_payments` para ventas viejas de Fudo (no hace falta para el arqueo, que solo mira ventas nuevas asignadas).

## Pruebas y despliegue

- Tests: asignación (dentro y fuera de la ventana, venta ya asignada, cancelada, varias cajas, práctica), apertura con hora anterior que toma ventas de Fudo, esperado con mapeo a Efectivo e informativo, venta Mixto con dos pagos, no contar `source='galia'`, falla de Fudo que no bloquea el cierre, historial de configuración.
- Migración: correrla up/down/up en un Postgres de test, backup de `sales` antes y conteos antes/después (regla de migraciones).
- Probar el flujo real local: importar ventas de Fudo de prueba (payload armado), abrir caja, ver el bloque, cerrar.
