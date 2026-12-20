# Monitor de cocina (KDS): diseño

**Fecha:** 2026-12-17
**Antecede:** `2026-10-13-pos-cocina-impresion-design.md` (estaciones, comandas por tanda, cola de impresión), `2026-10-10-pos-camarero-design.md`, `2026-12-14-pedidosya-pos-design.md`.

## Por qué

Hoy las comandas salen impresas y lo que pasa después no queda registrado: no sabemos cuánto espera una comanda antes de
que alguien la empiece, cuánto tarda cada producto ni cuánto queda un plato en el pase. Queremos:

1. **Ordenar el día a día:** una pantalla táctil en cada sitio de preparación con las comandas en orden de llegada, lo que
   lleva cada una y lo que está listo para retirar.
2. **Medir la cocina:** guardar los tiempos de cada comanda y de cada ítem para tener tiempos reales por producto, estación
   y franja horaria. Con esos datos, más adelante, **calcular los tiempos objetivo** de cada producto y de cada comanda.

## Decisiones de producto (Agustin, 17/12)

- **Genérico:** puede haber varias estaciones de preparación (una o más cocinas, barra, pastelería). Cada una con su pantalla.
- **Impresora o pantalla, configurable por estación.** Lo normal es una u otra, pero se pueden usar las dos a la vez.
- **Hardware táctil, sin mouse ni teclado:** tablet o monitor táctil de cocina. Todo se maneja con toques.
- **El plato lo retira el mozo** del pase y lo lleva a la mesa. La cocina marca *Lista*; el **mozo marca *Entregada***.
- **No hay tiempos objetivo hoy.** Se calculan con el uso. Hasta entonces, cada estación tiene umbrales de color editables.

## Conceptos

- **Estación de preparación:** las actuales `print_stations`. En la UI pasan a llamarse "Estaciones de preparación". Cada
  categoría de producto sigue apuntando a una estación (`product_categories.station_id`).
- **Comanda de pantalla (`kitchen_tickets`):** lo mismo que hoy genera una comanda impresa: los ítems de **una tanda de una
  venta para una estación**. Se crea en `confirm_pending`, en la misma transacción, igual que los trabajos de impresión.
- **Estados de un ítem en cocina:** `nuevo` → `en preparación` → `listo` → `entregado`. La comanda toma su estado de sus
  ítems activos (ver Reglas).

## Historias de usuario

### P1. Ver y avanzar las comandas en la pantalla de la estación

Como cocinero quiero ver las comandas de mi estación en orden de llegada y marcarlas con un toque, para saber qué hacer
primero y que el salón sepa qué está listo.

1. **Given** la estación Cocina tiene pantalla activa, **when** el mozo confirma una tanda con un tostado (categoría de
   Cocina) y un café (categoría de Barra), **then** en la pantalla de Cocina aparece una tarjeta nueva con el tostado, la
   mesa, el mozo, la tanda y la hora, en 5 segundos o menos, con un sonido; el café va a la pantalla o impresora de Barra.
2. **Given** una tarjeta *nueva*, **when** el cocinero la toca, **then** todos sus ítems pasan a *en preparación* y se guarda
   la hora de inicio.
3. **Given** una tarjeta *en preparación*, **when** la vuelve a tocar, **then** sus ítems pasan a *listo*, se guarda la
   hora y la tarjeta se mueve a la franja "Listas para retirar".
4. **Given** una tarjeta con tres ítems, **when** el cocinero toca un solo ítem, **then** solo ese ítem avanza un estado;
   la tarjeta queda *lista* cuando todos sus ítems activos están listos.
5. **Given** el cocinero tocó una tarjeta por error, **when** toca "Deshacer" (visible 10 s después de cada toque),
   **then** vuelve al estado anterior y se borra la hora registrada.
6. **Given** una tarjeta en "Listas para retirar", **when** el cocinero la toca, **then** vuelve a *en preparación*
   ("Recuperar"), para el caso de que se haya marcado lista antes de tiempo.

### P1. Configurar cada estación: impresora, pantalla o las dos

Como admin quiero elegir por estación si las comandas salen por impresora, por pantalla o por las dos.

1. **Given** una estación con impresora y `prints_orders` activado y `screen_enabled` desactivado (el comportamiento de
   hoy), **when** se confirma una tanda, **then** se imprime como ahora y no se crea comanda de pantalla.
2. **Given** `screen_enabled` activado y `prints_orders` desactivado, **when** se confirma una tanda, **then** se crea la
   comanda de pantalla y no se imprime.
3. **Given** las dos activadas, **then** se imprime y aparece en pantalla.

### P1. Registrar los tiempos

Como dueño quiero que cada comanda y cada ítem guarden sus horas, para medir la cocina sin que nadie anote nada.

1. **Given** una comanda que pasó por todos los estados, **then** quedan guardadas la hora de llegada (`confirmed_at` de la
   tanda), inicio, listo y entrega, y quién hizo cada paso.

### P2. Avisar al mozo y marcar *Entregada*

Como mozo quiero enterarme en el celular cuando un pedido de mis mesas está listo y marcarlo entregado al llevarlo.

1. **Given** una comanda de la mesa 4 queda *lista*, **when** el mozo tiene abierto el camarero, **then** la mesa 4 muestra
   la marca "Para retirar" en el plano y en la lista, y el teléfono vibra si lo permite.
2. **Given** el mozo abre la mesa 4, **then** ve arriba "Para retirar" con los ítems listos agrupados por estación, y un
   botón "Entregado" por estación y otro para todo.
3. **When** toca "Entregado", **then** los ítems pasan a *entregado*, se guarda la hora y quién, y la tarjeta desaparece de
   "Listas para retirar" en la pantalla de la estación.
4. **Given** una venta de mostrador o de PedidosYa, **then** el aviso y el botón "Entregado" aparecen en la caja (POS).

### P2. Vista "todo el día"

Como cocinero quiero ver la suma de lo pendiente para cocinar en tanda.

1. **Given** tres comandas pendientes con 2, 1 y 3 tostados, **when** toco "Todo el día", **then** veo "6 Tostado" (agrupado
   por producto, variante y modificadores, como se agrupa en el POS), solo con ítems *nuevos* y *en preparación*.

### P3. Reporte de tiempos de cocina

Como dueño quiero ver cómo funciona la cocina en el tiempo.

1. **Given** un rango de fechas y una estación, **then** veo para comandas y para ítems:
   - **Espera:** de la llegada al inicio.
   - **Preparación:** del inicio a listo.
   - **Total en cocina:** de la llegada a listo.
   - **En el pase:** de listo a entregado (mide al salón, no a la cocina).

   De cada uno, la mediana y el p90, por día, por día de semana y por franja horaria (las mismas franjas que
   `reports-franjas`).
2. Ranking de productos por tiempo de preparación (mediana, p90, cantidad de mediciones).
3. Carga: comandas en cola por franja horaria, y la dotación de esa franja tomada de los horarios (como en el análisis de
   tiempos), para ver si los picos de espera coinciden con poca gente.
4. % de comandas dentro del objetivo cuando haya objetivos (P4).
5. Exportable a Excel como el resto de los reportes.

### P4. Tiempos objetivo calculados

Como cocinero quiero ver en cada tarjeta cuánto debería tardar, según lo que lleva.

1. **Objetivo por producto:** el p80 del tiempo de preparación de ese producto en la estación, sobre los últimos 60 días,
   **si tiene al menos 20 mediciones válidas**. El admin puede fijarlo a mano por producto (pisa el calculado).
2. **Objetivo de la comanda:** el mayor objetivo de sus ítems (se preparan en paralelo) más un margen por cantidad
   (`+ 1 min por cada unidad por encima de 2 del ítem más lento`; configurable por estación). Se guarda en la comanda al
   crearla (`target_seconds`), para medir contra el objetivo vigente en ese momento.
3. **Given** una comanda con objetivo, **then** la tarjeta muestra una cuenta regresiva y su color pasa a amarillo al 80 %
   del objetivo y a rojo al superarlo.
4. **Given** una comanda sin objetivo (productos sin datos suficientes), **then** se usan los umbrales fijos de la estación.
5. Recálculo nocturno, en el worker, una vez por día.

### P5. PedidosYa: "pedido preparado"

**Given** una venta de PedidosYa cuyas comandas quedan todas *listas*, **then** se informa a PedidosYa *Mark Order as
Prepared* (cuando la integración esté prendida y validada en staging). Depende de la spec de PedidosYa.

## Requisitos

### Datos

Migración `c6b1_kitchen_display` (F1 y F2, implementadas).

- `print_stations`: `prints_orders` (Boolean, por defecto true: así quedan las estaciones existentes),
  `screen_enabled` (Boolean, por defecto false), `warn_after_minutes` (por defecto 8) y `late_after_minutes` (por
  defecto 15) para los colores sin objetivo, y `screen_seen_at` (última consulta de una pantalla de la estación).
- `kitchen_tickets`: `id`, `sale_id` (FK, índice), `station_id` (FK), `batch`, `status` (`new`, `in_progress`, `ready`,
  `delivered`, `cancelled`; índice `station_id, status`), `alert` (`void`, `note` o nulo), `is_practice` (copia de la
  venta), `created_at` (= hora de confirmación de la tanda), `started_at`, `ready_at`, `delivered_at`.
- `pos_sale_items`: `kitchen_ticket_id` (FK nulo), `prep_started_at`, `prep_started_by`, `prep_ready_at`,
  `prep_ready_by`, `delivered_at`, `delivered_by`.
- Módulo nuevo `Cocina` (admin sí, empleado no por defecto).
- Los pasos que le importan al salón quedan en `pos_sale_events` (`kitchen_ready`, `kitchen_recalled`,
  `kitchen_delivered`), así `/pos/changes` refresca la venta y el plano sin consultas nuevas.
- Pendiente para P4: `kitchen_targets` (`product_variant_id`, `station_id`, `computed_seconds`, `samples`,
  `manual_seconds`, `computed_at`), `kitchen_tickets.target_seconds` y el margen por cantidad de la estación.

### Reglas

- La comanda de pantalla se crea en `confirm_pending`, junto a `print_service.jobs_for_batch`, por cada estación activa con
  `screen_enabled`. La impresión respeta `prints_orders`.
- Estado de la comanda, derivado de sus ítems activos: `new` si ninguno empezó; `in_progress` si alguno empezó o está listo
  y no todos están listos; `ready` si todos están listos; `delivered` si todos están entregados; `cancelled` si todos se
  anularon. Las horas de la comanda son: `started_at`, la del primer ítem que empezó; `ready_at`, la del último ítem que
  quedó listo; `delivered_at`, la del último entregado.
- Tocar una tarjeta *nueva* la pone *en preparación*; tocar una *en preparación* la pone *lista*. Pasar de *nueva* a
  *lista* requiere dos toques (no hay atajo), así el inicio siempre se registra.
- "Deshacer" aparece 10 s después de cada toque y vuelve un paso atrás (`/back`). Tocar una tarjeta de "Listas para
  retirar" también la vuelve a *en preparación*. Una tarjeta con aviso solo se da por vista al tocarla.
- El backend valida las transiciones; dos pantallas de la misma estación pueden tocar la misma tarjeta: gana la primera y
  la segunda ve el estado nuevo.
- Las tarjetas *entregadas* y *anuladas* salen de la pantalla. Las *listas* quedan en "Listas para retirar" hasta que el
  mozo (o la caja) las entrega. Cobrar o cerrar la venta no cambia la comanda: en mostrador se cobra antes de que la
  cocina prepare.
- La pantalla muestra las comandas de las últimas 12 horas: lo que quedó colgado de otro día no aparece.

### Pantalla (`/cocina`)

- Pensada para pantallas táctiles apaisadas de 10" a 22", fondo oscuro, alto contraste, letra grande, zonas táctiles de
  al menos 64 px. Sin hover. Si no entran las tarjetas, se desplaza con el dedo.
- **Encabezado:** nombre de la estación, hora, contadores (nuevas, en preparación, listas), botón "Todo el día" y estado de
  conexión.
- **Tarjeta:** mesa o "Mostrador #n" o "PedidosYa #n", mozo, tanda, tiempo transcurrido grande; ítems con cantidad,
  producto, variante (si no es la única), modificadores y nota destacada. Color por tiempo (P1: umbrales de la estación;
  P4: objetivo). Ventas de práctica con la marca "PRÁCTICA".
- **Sonido** al llegar una comanda nueva (requiere un toque inicial para habilitar audio en el navegador).
- **Inicio de sesión:** una vez por dispositivo, con un usuario con el módulo nuevo `Cocina` (permisos en el backend con
  `module_required`). La sesión se mantiene. El dispositivo elige su estación de una lista y la recuerda (`localStorage`);
  cambiarla pide mantener apretado 3 s el nombre de la estación, para que no se cambie sin querer.
- Consulta `GET /api/v1/kitchen/stations/<id>/board` cada 3 s con la pestaña visible (mismo enfoque que
  `usePosChanges`; sin WebSockets, ver spec de impresión). Si falla la red, muestra un aviso rojo y la última foto.

### API (blueprint `kitchen`, `/api/v1/kitchen`)

| Ruta | Permiso |
|---|---|
| `GET /stations` (con pantalla activa) | `Cocina` |
| `GET /stations/<id>/board` (activas, listas para retirar y anuladas sin ver; registra la conexión) | `Cocina` |
| `POST /tickets/<id>/advance`, `/tickets/<id>/back`, `/tickets/<id>/ack`, `/items/<id>/advance`, `/items/<id>/back` | `Cocina` |
| `GET /ready` (lo listo para retirar y las estaciones con pantalla sin conexión) | `POS` o `Camarero` |
| `POST /tickets/<id>/deliver`, `/sales/<id>/deliver` (todo lo listo de la venta) | `POS` o `Camarero` |
| `GET /reports/kitchen-times` (P3), `/config/targets` (P4) | admin |

La lógica va en `services/kitchen/` (sin lógica en las rutas) y los errores con `PosError`.

### Configuración (admin)

- **Ajustes del POS → Estaciones de preparación:** nombre, orden, activa, "Imprime comandas", "Pantalla de cocina",
  umbrales amarillo y rojo (en minutos).

"Todo el día" se calcula en la pantalla con las comandas del tablero (no tiene ruta propia).

### Salón y caja (F2)

- **Camarero:** franja verde arriba con "Para retirar" y las mesas del mozo (o de todos, con "Ver todas"); vibra cuando
  aparece algo suyo. En el plano y la lista, la mesa muestra "Para retirar". Dentro de la venta, un recuadro con los
  ítems listos y el botón "Entregado".
- **Caja:** indicador "Para retirar" en la barra superior con lo listo de todas las estaciones y "Entregado" por
  comanda (mostrador y PedidosYa). Se pone rojo si una estación con pantalla lleva más de 30 s sin consultar.
- Consultan `GET /kitchen/ready` cada 5 s.
- **P4:** en la ficha del producto, "Tiempo objetivo": calculado (con cantidad de mediciones) y campo para fijarlo a mano.

## Casos borde

- **Anulación de un ítem ya en pantalla:** el ítem queda tachado en rojo con "ANULADO" y el motivo hasta que el cocinero
  toque la tarjeta (el toque solo confirma que lo vio, no avanza el estado). Si se anulan todos los ítems, la tarjeta
  entera queda en rojo "ANULADA" hasta el toque.
- **Nota agregada a un ítem confirmado** (hoy genera comanda de nota): la nota aparece en el ítem con la marca "NOTA NUEVA".
- **Mover de mesa:** la tarjeta muestra la mesa nueva (se lee de la venta en cada consulta).
- **Dividir la venta:** los ítems movidos conservan su comanda y su estado; el aviso de "para retirar" sale en la venta
  donde está cada ítem.
- **Venta cobrada antes de que salga** (mostrador, PedidosYa): la comanda sigue en la pantalla y en "Para retirar" de la
  caja hasta que alguien marca *Entregado*. Si nadie lo marca, deja de mostrarse a las 12 horas y no cuenta para el
  tiempo "en el pase".
- **Ítems sin estación** (hoy van a la impresora de caja marcada como cocina): no van a ninguna pantalla. Se informa en
  Ajustes las categorías sin estación.
- **Estación sin impresora propia** (con *Imprime comandas* activado y sin impresora activa asignada): sus comandas
  salen por la impresora de caja marcada como cocina, con el nombre de la estación como título. Así, para poner una
  pantalla en un local que imprime todo en la caja, se crea la estación, se le asignan las categorías y las comandas
  siguen saliendo en la misma impresora (`print_service.order_printer`). Si no hay impresora de caja marcada como
  cocina, la estación no imprime.
- **Estación con pantalla pero sin ningún dispositivo conectado** (más de 30 s sin consultas): la caja muestra el aviso,
  igual que con un punto de impresión caído, para pasar a imprimir. Si la estación también imprime (impresión activada y
  una impresora activa, propia o la de caja marcada como cocina), no se avisa: las comandas igual salen en papel.
- **Solo mirar** (botón **Solo mirar** de cada estación en la lista, o `/cocina?solo_mirar=1`): la pantalla muestra lo
  mismo pero sin acciones, no deja recordada la estación en el dispositivo y **Salir** vuelve a la lista, y su consulta
  (`?solo_mirar=1`) no escribe nada, ni siquiera la última consulta de la estación. Sirve para ver el monitor con
  comandas reales sin cambiar la operación (por ejemplo, en una estación que imprime y tiene la pantalla activada).
- **Estación que deja de tener pantalla:** la tablet vuelve a la lista de estaciones.
- **Datos sucios:** no cuentan para tiempos de preparación los ítems marcados listos menos de 15 s después de empezar, ni
  las ventas de práctica. Las comandas que se marcan listas en masa al final (muchas en el mismo minuto) se señalan en el
  reporte.
- **Tiempo de preparación por producto con comandas de varios ítems:** si se marca la comanda entera, todos sus ítems
  comparten el tiempo. Para el objetivo por producto (P4) cuentan las mediciones de comandas de un solo producto y las de
  ítems marcados de a uno; el resto entra en los tiempos de comanda.
- **Día de negocio que cruza la medianoche:** los reportes agrupan por `business_date` de la venta.
- **Hora:** todo en `America/Argentina/Buenos_Aires` en pantalla y reportes.

## Fases sugeridas

1. **F1 (P1), hecha:** configuración por estación, comandas de pantalla, `/cocina`, estados, deshacer y registro de tiempos.
2. **F2 (P2), hecha:** aviso y "Entregado" en el camarero y la caja; "Todo el día".
3. **F3 (P3):** reporte de tiempos de cocina.
4. **F4 (P4):** tiempos objetivo calculados y manuales.
5. **F5 (P5):** "pedido preparado" a PedidosYa.

## Fuera de alcance

- Bump bar o teclado físico (las pantallas son táctiles).
- Ruteo de un mismo producto a distintas estaciones según la carga.
- Cursos (entrada, principal) y "retener" o "disparar" pasos.
