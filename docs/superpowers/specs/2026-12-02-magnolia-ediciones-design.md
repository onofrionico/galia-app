# Cena Magnolia: varias ediciones (una fecha a la vez)

## Por qué
La cena con Magnolia Cocina se quiere repetir en otras fechas sin armarla de cero. Cambiar la fecha del mismo evento
mezclaría las reservas, cupos, señas y cocina de una cena con la siguiente: cada fecha tiene que ser una edición propia.

## Decisiones del usuario
1. **Una fecha a la vez**: la landing `/magnolia` muestra solo la próxima cena (opción A).
2. **Cada fecha es una edición nueva del mismo evento** (enfoque 1): un `dinner_events` por fecha, agrupados por serie.
3. La fecha se carga/edita desde Galia (lo del PR #81 se suma a este trabajo, misma rama).

## Diseño
- **Migración `c4a0_dinner_editions` sobre `c3a0`**: agrega `dinner_events.series` (String 40, NOT NULL). La cena del
  11/12 queda con `series='magnolia'` y su slug actual `magnolia`. Solo agrega una columna: no toca reservas.
- **Edición actual de una serie**: la de fecha más cercana con `event_date >= hoy` (hora Argentina); si todas pasaron,
  la última. Se calcula, no se guarda.
- **API pública**: `/api/public/dinner/<series>` y `/<series>/reservations` resuelven siempre a la edición actual, así la
  landing no cambia de URL. Las reservas se crean solo en la edición actual. Códigos, links de pago, `mp-notify` y mails
  siguen igual (van por reserva).
- **Reservas cerradas si la fecha pasó**: `is_open` también da cerrado cuando `event_date` < hoy.
- **Landing sin fecha próxima**: si la edición actual ya pasó, muestra "Pronto anunciamos la próxima fecha" (en lugar de
  "Próximamente … para el <fecha pasada>"), con el link a Instagram como el estado actual.
- **Admin (permiso Eventos, igual que hoy)**:
  - `GET /api/dinner/series/<series>/editions` → lista `{slug, event_date, is_current, reservations_open, confirmed_seats}`
    ordenada por fecha.
  - `POST /api/dinner/series/<series>/editions` con `{event_date}` → crea una edición copiando de la última (por fecha):
    nombre, presentación, incluye, bebida, dirección, precios (menú, maridaje, infantil), % de seña, cupo total, minutos de
    apartado, medio de pago de la seña, horarios con su cupo y los platos activos. Arranca con reservas cerradas y sin
    fecha de cierre. Slug `<series>-AAAA-MM-DD`. Rechaza fecha pasada o una fecha que ya tenga edición en la serie. Deja
    `edition_created` en el historial de la edición nueva con la edición de origen.
  - Las rutas `/dinner/events/<slug>` siguen siendo por edición. Editar la fecha (PR #81) también rechaza una fecha que
    ya tenga otra edición de la serie.
- **Galia › Cena Magnolia**: arriba de las pestañas, un selector de fecha ("vie 11/12 · actual") que arranca en la
  edición actual y permite mirar las anteriores con sus reservas, cocina y menú; al lado, "Nueva fecha" (pide el día,
  crea la edición y la selecciona). El servicio del frontend pasa a recibir el slug de la edición en lugar del fijo.
- **Caja**: `_outside_cash_methods` ya toma el medio de seña de todos los eventos: sin cambios.

## Enfoques considerados
- Tabla "serie" separada de las ediciones: más prolijo en papel, pero reacomoda precios/textos y migra datos de prod a
  días de la cena. Descartado.
- Reusar el mismo evento y archivar reservas al cambiar la fecha: mezcla historiales y arriesga datos reales. Descartado.
- Una edición por fecha agrupada por serie (elegido): cambio mínimo, cada fecha con sus reservas, la del 11/12 intacta.

## Queda a criterio de quien lo construya
- Textos exactos del selector y del estado "sin fecha próxima" de la landing, siguiendo los existentes.
- Si la copia de platos respeta el orden actual (sí, se copia `position`).

## Fuera de alcance
- Varias fechas abiertas a la vez, eventos con otras cocinas, avisar a clientes si cambia la fecha.
