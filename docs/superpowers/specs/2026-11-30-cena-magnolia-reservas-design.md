# Cena pop-up Magnolia Cocina × Galia — reservas con seña por Mercado Pago

Fecha: 2026-11-30 · Rama: `feature/evento-magnolia`

## Intención

Galia organiza una cena pop-up con Magnolia Cocina. Necesitamos una landing pública donde la gente
reserve su lugar, elija el menú de cada comensal y pague una seña del 50% con Mercado Pago para
confirmar la reserva. Es **solo para esta cena**: no se construye un módulo genérico de eventos.

Éxito: la gente reserva sola desde el celular, los cupos nunca se sobrevenden, la reserva se confirma
sola cuando se acredita la seña, el cliente recibe un mail de Galia y la cocina sabe cuántas porciones
de cada plato preparar.

## Objetivos

- Landing pública con la presentación de la cena y el formulario de reserva.
- Reserva con: nombre, mail y teléfono, horario, cantidad de comensales y, por comensal, entrada,
  plato principal, maridaje opcional, menú sin TACC, menú vegetariano y un espacio para especificar
  alergias (todo por comensal).
- Cupos: 4 horarios (20:30, 21:00, 21:30, 22:00) con máximo 15 personas cada uno y tope total de 50
  personas para la cena. Se corta por lo que se llene primero.
- Seña del 50% del total con Mercado Pago Checkout Pro; la reserva se confirma sola al acreditarse.
- Mientras se paga, los lugares quedan apartados 15 minutos; si no se paga, se liberan solos.
- Mail de confirmación desde el Gmail de Galia.
- Listado de reservas y resumen para cocina dentro de Galia, solo para quien tenga el permiso nuevo.

## No-objetivos

- Módulo genérico para armar otros eventos (pantallas de alta de eventos, menús, horarios).
- Elegir el postre (se elige en la cena).
- Cobrar el saldo online: el 50% restante se cobra esa noche con el POS (ver "Seña en el POS").
- Devoluciones automáticas o cancelaciones hechas por el cliente: las maneja el admin a mano.
- Login del cliente (Google, cuenta, wallet de cafecitos).

## Anti-objetivos (sería un fracaso aunque "funcione")

- Que se vendan más lugares que los disponibles por horario o en total.
- Que alguien pague y su reserva no quede registrada, o quede confirmada sin pago acreditado.
- Que el precio o la seña se calculen en el navegador y se confíe en ese valor.
- Que precios, cupos, horarios o el menú queden escritos en el código (regla del proyecto: van en la base).

## Reglas de negocio (decididas por el usuario)

- **Fecha:** viernes 11/12/2026.
- **Menú por comensal (pasos):** entrada (se elige en el formulario), plato principal (se elige en el
  formulario), bebida, postre (se elige en la cena), café y agua libre. Bebida, postre, café y agua van
  incluidos y se muestran en la landing y el mail, pero no se eligen.
- **Precio:** menú completo **$55.000** por comensal, cualquiera sea la entrada y el principal.
  Maridaje opcional **+$15.000** por comensal. Ej.: 2 comensales, uno con maridaje → total $125.000,
  seña $62.500.
- **Maridaje:** opcional **por comensal**; suma un monto fijo a cada comensal que lo elige.
- **Total** = comensales × precio del menú + (comensales con maridaje × precio del maridaje).
- **Seña** = 50% del total (el porcentaje se guarda en la config del evento). Redondeo: a peso entero
  hacia arriba (decisión del builder si hace falta otro criterio, mostrarlo igual en landing, MP y mail).
- **Contacto:** nombre, mail y teléfono, **los tres obligatorios** (mail para la confirmación,
  teléfono para avisos por WhatsApp).
- **Seña en ventas, caja y facturación (opción A elegida):** la noche de la cena se carga en el POS
  **una sola venta por el total** de la mesa y la seña entra como un pago ya hecho, vinculado a la
  reserva. No suma al cajón; la venta, el ticket, la factura y los reportes muestran el total real.
- **Horario:** cada reserva va a un solo horario. No se puede pedir más comensales que los lugares que
  quedan en ese horario ni en el total.
- **Lugares apartados (opción A elegida):** al tocar "Pagar seña", la reserva queda `pendiente` con sus
  lugares apartados 15 minutos; el link de Mercado Pago vence en ese mismo plazo. Si se acredita,
  pasa a `confirmada`; si no, vence y los lugares vuelven a estar disponibles.
- Precios, porcentaje de seña, minutos de reserva, cupos y menú: en la base, no en el código.

## Enfoques considerados

1. **Dentro de Galia (elegido).** Página nueva en la carta (`menu-site`), endpoints públicos en el
   backend Flask que controlan cupos, Checkout Pro con la cuenta de Mercado Pago ya configurada en
   Galia, confirmación por aviso de pago y mail por SMTP desde el Gmail de Galia. Todo en el mismo repo
   y con recursos que ya usan (preferencia del usuario por desarrollos propios).
2. **Google Form + link de pago fijo.** Descartado: no controla cupos por horario, no aparta lugares
   mientras se paga ni confirma solo; todo quedaría para conciliar a mano.
3. **Plataforma de tickets externa.** Descartado: comisión propia, no permite la elección de entrada y
   principal por comensal como se quiere y deja las reservas fuera de Galia.

## Cómo funciona hoy (lo que se reusa)

- **Carta pública** `menu-site` (Vite + React + Tailwind) en galia-carta.onrender.com, con varias
  entradas en `vite.config.js` (`index`, `links`, `cafecitos`) y rewrites en `render.yaml`. La landing
  sigue ese patrón: `magnolia.html` → ruta `/magnolia`.
- **API pública** con prefijo `/api/public/...` y `rate_limit` (ver `routes/loyalty_public.py`).
- **Mercado Pago:** `MpSettings` guarda el token cifrado (test/producción, `environment`) y el secreto
  del webhook; `services/mercadopago/client.py` tiene el cliente HTTP (hoy solo Point: órdenes,
  pagos/search); `routes/mercadopago.py` expone `POST /api/mercadopago/webhook` con verificación de
  firma y hoy solo procesa avisos `order*`. Hay un `FakeMercadoPago` para tests.
- **Permisos:** `module_required('<Módulo>', ...)`; cada módulo nuevo tiene su permiso, al principio
  asignado solo al admin.
- **Migraciones:** Flask-Migrate; head actual en `main`: `c0a0_fudo_sales_in_cash`. Se aplican solas
  en el build de Render.
- **Mail:** hoy Galia no manda mails. Se agrega.

## Diseño

### Datos (tablas nuevas; nombres a criterio del builder)

- **`dinner_events`** — una fila para esta cena: nombre, descripción/texto de presentación, fecha de la
  cena (2026-12-11), lista de pasos incluidos del menú (bebida, postre, café, agua libre), precio del
  menú (55000), precio del maridaje (15000), porcentaje de seña (50), cupo total (50), minutos de
  reserva (15), `reservations_open` (bool) y fecha/hora de cierre de reservas (opcional), `slug`
  (`magnolia`).
- **`dinner_event_slots`** — horarios: evento, hora (20:30, 21:00, 21:30, 22:00), cupo (15), orden.
- **`dinner_event_options`** — opciones del menú: evento, curso (`entrada` | `principal`), nombre,
  descripción, orden, activa.
- **`dinner_reservations`** — código público corto y no adivinable, evento, horario, nombre, mail,
  teléfono, cantidad de comensales, total, seña, estado
  (`pendiente` | `confirmada` | `vencida` | `cancelada` | `pagada_sin_lugar`), `hold_expires_at`,
  `mp_preference_id`, `mp_payment_id`, monto pagado, `paid_at`, `email_sent_at`, cancelación con
  quién/cuándo/motivo (borrado lógico, nunca físico), `created_at`.
- **`dinner_reservation_guests`** — reserva, número de comensal, entrada elegida, principal elegido,
  maridaje (bool), sin TACC (bool), vegetariano (bool), alergias (texto libre, opcional).

Carga de datos de la cena: script idempotente que corre en el deploy (como el recetario, PR #47),
con los valores reales que pase el usuario. Mientras no los tengamos, el script usa placeholders y
`reservations_open = false`, así la landing muestra "Próximamente" en vez de vender con datos falsos.

### Cupos

- Lugares ocupados de un horario = comensales de reservas `confirmada` + reservas `pendiente` con
  `hold_expires_at` en el futuro. Lo mismo sumando todos los horarios para el tope total.
- La creación de la reserva toma un lock (`SELECT ... FOR UPDATE` sobre la fila del evento) antes de
  contar y crear, para que dos reservas simultáneas no pasen el cupo. CI ya corre tests contra Postgres.
- Las reservas pendientes vencidas se pasan a `vencida` en forma perezosa (al calcular cupos o al
  consultar), sin cron.

### Flujo público

1. `GET /api/public/dinner/magnolia` → datos de la cena, menú, precios y lugares libres por horario y
   en total (sin datos de otras reservas).
2. `POST /api/public/dinner/magnolia/reservations` con contacto, horario y comensales. El backend valida
   todo, **recalcula** total y seña, verifica cupos con lock, crea la reserva `pendiente` con
   `hold_expires_at = ahora + 15 min`, crea la preferencia de Checkout Pro y devuelve el `init_point`
   y el código. Si no hay lugar, 409 con los lugares actuales.
3. La preferencia de Checkout Pro lleva: un ítem "Seña Cena Magnolia — N comensales" por el monto de la
   seña, `external_reference` = código de reserva, `notification_url` al webhook de Galia, `back_urls`
   a `/magnolia?reserva=<código>` y vencimiento (`expiration_date_to`) igual al `hold_expires_at`.
   Mail del pagador si lo cargó.
4. **Confirmación por aviso:** el webhook `POST /api/mercadopago/webhook` se extiende para avisos de
   tipo `payment`: con el id, Galia **consulta el pago a la API de MP** (no confía en el cuerpo del aviso),
   busca la reserva por `external_reference` y, si el pago está `approved` y el monto coincide con la
   seña, la pasa a `confirmada` (idempotente: un segundo aviso no hace nada). Luego manda el mail.
5. **Vuelta del checkout:** la landing con `?reserva=<código>` consulta
   `GET /api/public/dinner/reservations/<código>` y muestra el estado. Si sigue `pendiente`, el backend
   puede consultar a MP por `external_reference` (respaldo por si el aviso no llegó) y la landing
   reintenta unos segundos. Pantalla final: "Reserva confirmada", código, horario, detalle por
   comensal, seña pagada y saldo a pagar en la cena.
6. **Pago tardío:** si el pago se acredita después de vencida la reserva, se confirma si todavía hay
   lugar **en su horario original y dentro del tope total** (no se la mueve de horario); si no, queda `pagada_sin_lugar` y aparece destacada en Galia para que el admin la resuelva
   (devolución manual o lugar extra). No se devuelve solo.

### Mail de confirmación

- SMTP de Gmail (`smtp.gmail.com:587`, STARTTLS) con contraseña de aplicación de la cuenta de Galia.
  Variables de entorno en Render: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`
  (nombre visible "Galia Café"). Sin ellas, el envío se saltea y queda logueado.
- Se manda una vez al confirmarse (`email_sent_at`), en HTML simple con la marca de Galia y versión texto:
  código, fecha y horario, detalle por comensal, maridajes, total, seña pagada, saldo, dirección y
  aclaración de que el postre se elige en la cena.
- Si falla, la reserva igual queda confirmada; el error se loguea y desde Galia se puede reenviar.

### Seña en el POS (la noche de la cena)

- Medio de pago nuevo en la base, "Seña online (Mercado Pago)" (`PaymentMethod`, `kind` no efectivo,
  `is_mercadopago`), creado por la migración/script de carga; no se elige a mano como cualquier medio.
- En el panel de venta del POS, acción "Aplicar seña de reserva": se busca la reserva confirmada por
  código, nombre o teléfono y se agrega un `PosPayment` con ese medio por el monto de la seña,
  vinculado a la reserva (`mp_payment_id` del pago de Checkout Pro y referencia a la reserva).
- Una reserva solo se puede aplicar una vez: queda marcada como aplicada a esa venta. Si el pago se
  anula en el POS (con motivo, como siempre), la seña vuelve a quedar disponible para aplicar.
- El pago de seña no cuenta como cobro del turno: el arqueo y el efectivo del cajón no lo esperan
  (se muestra aparte como "Señas aplicadas" para que la diferencia cierre). La facturación del total
  sigue las reglas fiscales actuales del POS para pagos de Mercado Pago.
- El listado de reservas en Galia muestra si la seña ya se aplicó y a qué venta.

### Galia (pantalla interna)

- Permiso nuevo `Eventos` (asignado al admin; se puede dar a otros después).
- Pantalla "Cena Magnolia":
  - **Resumen:** lugares confirmados / apartados / libres por horario y total; seña cobrada total.
  - **Cocina:** porciones de cada entrada y cada principal, maridajes, cantidad de menús sin TACC y
    vegetarianos, y lista de alergias, por horario y total (solo
    reservas confirmadas).
  - **Reservas:** tabla con código, horario, nombre, contacto, comensales, estado, seña, saldo,
    alergias/sin TACC/vegetariano destacados; detalle por comensal. Filtros por estado y horario.
  - **Acciones:** cancelar con motivo obligatorio (libera los lugares; la devolución de la seña la hace
    el admin en Mercado Pago), reenviar mail. Las `pagada_sin_lugar` se destacan.
  - **Cambiar horario** (agregado 2026-12-10): el admin pasa una reserva `confirmada`, `pendiente`
    (con el apartado vigente) o `pagada_sin_lugar` a otro horario de la misma cena. Solo si en el
    horario nuevo entran todos sus comensales (cupo del horario y total, sin contarse a sí misma); si no,
    se rechaza con los lugares que quedan. Queda en el historial (`reservation_slot_changed`).
    - Given una confirmada de 2 a las 21:00 y lugar a las 22:00, When el admin la pasa a las 22:00,
      Then libera los 2 lugares de las 21:00, ocupa 2 de las 22:00 y, si el admin dejó tildado
      "Avisarle al cliente por mail" (por defecto sí), le llega el mail de confirmación con el aviso
      "Cambiamos el horario de tu reserva".
    - Given una `pagada_sin_lugar`, When el admin la pasa a un horario con lugar, Then queda
      `confirmada` y le llega el mail de confirmación de siempre.
    - Given un horario sin lugar suficiente, When el admin intenta pasarla, Then 409 y la reserva no cambia.
    - Canceladas y vencidas no se mueven.
  - **Invitar a Mis cafecitos** (agregado 2026-12-10, decidido por Agustin): en el Resumen, un botón
    manda un mail de invitación a sumarse a Mis cafecitos a quienes tienen una reserva `confirmada`
    de esa edición. No se crean cuentas: la persona se registra si quiere (sus datos de la reserva no
    alcanzan como consentimiento para fidelización ni promos).
    - Una sola vez por mail (sin distinguir mayúsculas), aunque reserve varias veces o en varias
      ediciones: se marca `loyalty_invite_sent_at` en sus reservas.
    - No va a quien ya tiene cuenta en Mis cafecitos con ese mail.
    - Si un mail falla, sigue con los demás y ese queda pendiente para el próximo envío.
    - El envío queda en el historial (`loyalty_invites_sent`, con enviados y fallidos).
  - **Reservas cargadas a mano** (agregado 2026-12-15): botón "Nueva reserva" para las que llegan por WhatsApp,
    teléfono o en persona, con link de pago de MP o sin seña. Ver
    `2026-12-15-magnolia-reservas-manuales-design.md`.
- **Menú editable desde Galia:** los platos todavía no están definidos, así que la pantalla permite
  cargar y editar las opciones de entrada y de principal (nombre, descripción, orden, activa) y la
  descripción de la bebida incluida. Una opción que ya fue elegida en alguna reserva no se borra: se
  desactiva. Los cambios quedan con quién y cuándo.
- **Abrir/cerrar reservas** desde la pantalla. No se pueden abrir sin al menos una entrada y un
  principal activos.
- Editar precios y cupos desde la pantalla: fuera de alcance (se cambian con el script de carga).

### Landing (`/magnolia`)

- Estilo del sistema de diseño de Galia (Anton + Poppins, paleta oficial, regla de contraste), pensada
  primero para celular.
- Arriba: Magnolia Cocina × Galia, fecha, menú con opciones, precio por persona, maridaje, lugares libres.
- Formulario: contacto → horario (con lugares libres de cada uno; los llenos deshabilitados) →
  cantidad de comensales (tope = lugares libres) → por comensal entrada, principal, maridaje, sin TACC,
  vegetariano y alergias → total, seña y botón "Pagar seña con Mercado Pago".
- Estados: "Próximamente" (cerrada), "Agotado", error de cupo al enviar (refresca lugares), vuelta del
  pago (confirmada / procesando / no se completó con opción de reintentar si la reserva no venció).
- Texto e imágenes de Magnolia: los provee el usuario; mientras tanto, placeholders.

## Seguridad y robustez

- Endpoints públicos con `rate_limit`; validación estricta (nombre, mail y teléfono obligatorios, comensales ≥ 1, opciones existentes y
  activas del curso correcto, horario del evento, contacto válido).
- El código de reserva no es adivinable; la consulta pública por código no expone datos de otras
  reservas.
- El monto siempre se calcula en el backend; el webhook confirma solo con el pago consultado a MP.
- Ambiente de MP: usa el `environment` de `MpSettings` (test/producción), igual que el Point.

## Pruebas

- Tests de backend: cálculo de total y seña; aplicar y anular la seña en el POS y su efecto en el arqueo; cupos por horario y total; vencimiento de apartados;
  concurrencia del cupo en Postgres; webhook `payment` (aprobado, rechazado, duplicado, monto distinto,
  pago tardío con y sin lugar); envío de mail con SMTP falso; permisos de la pantalla interna.
- Antes de dar por terminado: levantarlo local y probar el flujo completo con credenciales de prueba de
  Mercado Pago (usuario de test) y el mail llegando a una casilla real.

## Decisiones del diseñador (revisables por el usuario)

- **Cuenta de Mercado Pago:** se usa el mismo token de `MpSettings` (el access token es de la cuenta,
  sirve para Point y Checkout Pro) y el mismo secreto del webhook; igual el webhook re-consulta el pago a
  la API, así que la firma no es la única defensa. En ambiente `test` hacen falta usuarios de prueba
  comprador/vendedor de MP para probar el checkout. Si al probar el token no puede crear preferencias,
  se vuelve al usuario antes de agregar credenciales nuevas.
- **Conciliación:** los pagos de Checkout Pro que aparezcan en la conciliación de MP se reconocen por su
  `external_reference` (código de reserva) y se muestran como "Seña Cena Magnolia" en vez de quedar
  como no conciliados.
- **Cambios de precio:** el script de carga actualiza la config del evento, pero las reservas ya creadas
  conservan su total y seña guardados; nunca se recalculan.
- **Cierre de reservas:** la fecha de cierre solo impide reservas nuevas; las reservas pendientes y los
  pagos en curso siguen las reglas normales de apartado y pago tardío.

## Lo que queda al builder

- Nombres de tablas, endpoints y componentes; estructura del servicio.
- Formato del código de reserva; criterio de redondeo de la seña (siempre consistente).
- Diseño visual fino de la landing y del mail dentro del sistema de diseño de Galia.
- Dónde vive la pantalla interna en el menú de Galia.

## Pendiente del usuario (datos, no diseño)

- Opciones de entrada y de plato principal (con descripción), y qué es la "bebida" incluida.
- Texto e imágenes de Magnolia Cocina para la landing; dirección/indicaciones para el mail.
- Habilitar contraseña de aplicación en el Gmail de Galia y cargar las variables SMTP en Render.
