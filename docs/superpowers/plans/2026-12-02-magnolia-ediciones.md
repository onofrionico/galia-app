# Cena Magnolia: ediciones — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Repetir la cena Magnolia en varias fechas: una edición (`dinner_events`) por fecha agrupada por serie, la landing muestra la próxima y Galia crea ediciones copiando la última.

**Architecture:** Columna `series` en `dinner_events`; un módulo `services/dinner/editions.py` resuelve la edición actual, lista y crea ediciones. La API pública resuelve `<series>` → edición actual; la admin sigue por slug de edición y suma rutas de serie. Galia guarda la edición elegida en la página y se la pasa a las pestañas; la landing suma un estado "sin fecha próxima".

**Tech Stack:** Flask + SQLAlchemy + Alembic (batch), pytest; React + TanStack Query (Galia), React + Vite (menu-site), vitest.

**Spec:** `docs/superpowers/specs/2026-12-02-magnolia-ediciones-design.md`

## Global Constraints
- Migración `c4a0_dinner_editions`, `down_revision = 'c3a0_dinner_cancel_email'`; solo agrega `series` (String 40, NOT NULL, indexada), las filas existentes quedan `'magnolia'`. No toca reservas.
- "Hoy" es la fecha de Argentina: `app.utils.timezone_utils.get_current_date_argentina()`.
- Edición actual = menor `event_date >= hoy` de la serie; si no hay, la de mayor `event_date`.
- Slug de edición nueva: `f'{series}-{event_date.isoformat()}'`. La edición existente conserva el slug `magnolia`.
- Permiso: módulo `Eventos` (`_guard` existente). Todo cambio deja `DinnerChangeLog`.
- Textos: "Ya hay una cena ese día", "La fecha no puede ser pasada", landing "Pronto anunciamos la próxima fecha".
- Backend tests: `C:/Users/onofr/Desktop/galia-app/backend/venv/Scripts/python.exe -m pytest` desde `galia-magnolia/backend`.

## Review Focus
1. Reserva iniciada en la landing justo cuando la edición pasa a ser otra (medianoche): `create` debe usar la edición actual, nunca una pasada → test `test_reservation_goes_to_current_edition`.
2. Pago/mail de una reserva de la edición anterior después de crear una nueva: sigue funcionando por código → test `test_old_reservation_status_still_works`.
3. Mover la fecha de una edición a un día que ya tiene otra → 400 "Ya hay una cena ese día" → en `test_event_date_is_editable`.
4. Copia de una edición con platos inactivos: no se copian; los activos mantienen `position` → `test_create_edition_copies_last`.
5. Cambiar de edición en Galia y que una pestaña muestre datos cacheados de otra: las query keys llevan el slug → revisado en la prueba local del Task 5.

---

### Task 1: Serie en el modelo y migración

**Files:**
- Modify: `backend/app/models/dinner.py` (DinnerEvent)
- Create: `backend/migrations/versions/c4a0_dinner_editions.py`
- Modify: `backend/tests/dinner_helpers.py` (`make_event`)

**Interfaces:**
- Produces: `DinnerEvent.series: str`; `make_event(..., slug='magnolia', event_date=date(2026, 12, 11), series='magnolia')`.

- [ ] Agregar `series = db.Column(db.String(40), nullable=False, index=True)` al modelo y los tres parámetros a `make_event` (defaults de arriba).
- [ ] Migración: `batch_alter_table` agrega `series` nullable, `UPDATE dinner_events SET series = 'magnolia'`, luego `alter_column(nullable=False)` y `create_index('ix_dinner_events_series')`. Downgrade: drop index y columna.
- [ ] Run: `pytest tests -k dinner -q` → Expected: todos pasan (82 passed).
- [ ] Commit `feat(magnolia): serie de ediciones en dinner_events`.

### Task 2: Servicio de ediciones (actual, lista, creación)

**Files:**
- Create: `backend/app/services/dinner/editions.py`
- Modify: `backend/app/services/dinner/reservations.py` (`is_open`, `create`)
- Test: `backend/tests/test_dinner_editions.py`

**Interfaces:**
- Consumes: `DinnerEvent.series`, `make_event` de Task 1.
- Produces:
  - `current_edition(series: str, today: date | None = None) -> DinnerEvent` (404 `DinnerError('La cena no existe', 404)` si la serie no tiene ediciones).
  - `is_upcoming(event, today=None) -> bool` (`event_date >= hoy`).
  - `list_editions(series: str) -> list[dict]` con `{slug, event_date (iso), is_current, reservations_open, confirmed_seats}` ordenada por fecha asc; `confirmed_seats` de `capacity.availability`/summary existente.
  - `create_edition(user, series: str, body: dict) -> DinnerEvent`.
  - `check_date_free(series, event_date, exclude_id=None)` → `DinnerError('Ya hay una cena ese día')`.
  - `reservations.create(series, payload)` ahora resuelve con `current_edition(series)`.

- [ ] Escribir tests (fallan):
  - `test_current_edition_picks_next_upcoming`: ediciones 11/12/2026 y 15/1/2027; con `today=date(2026,12,2)` → la del 11/12; con `today=date(2026,12,12)` → la del 15/1; con `today=date(2027,2,1)` → la del 15/1 (la última).
  - `test_is_open_false_after_event_date`: edición abierta con fecha pasada → `reservations.is_open(event, ...)` False (usar `today` inyectable o monkeypatch de `get_current_date_argentina`).
  - `test_create_edition_copies_last`: última edición con kids price, un plato inactivo y fecha de cierre; `create_edition(user, 'magnolia', {'event_date': '2027-01-15'})` → slug `magnolia-2027-01-15`, `reservations_open` False, `reservations_close_at` None, mismos precios/% seña/cupo/hold/medio de seña/textos/includes, 4 horarios con mismos label/capacity/position, solo platos activos con su `position`, log `edition_created` con `{'from': 'magnolia', 'event_date': '2027-01-15'}`.
  - `test_create_edition_rejects_past_and_duplicate`: fecha pasada → "La fecha no puede ser pasada"; `'2026-12-11'` → "Ya hay una cena ese día"; inválida → "La fecha de la cena es inválida".
  - `test_reservation_goes_to_current_edition`: con dos ediciones abiertas y `today` 12/12, `reservations.create('magnolia', payload)` crea en la del 15/1.
  - `test_old_reservation_status_still_works`: reserva en la edición vieja, se crea una nueva, `by_code` + `public_dict` siguen devolviendo la vieja con su fecha.
- [ ] Run: `pytest tests/test_dinner_editions.py -q` → Expected: FAIL (módulo no existe).
- [ ] Implementar `editions.py`; mover `_event_date` de admin a `editions.parse_event_date(value) -> date` (admin la importa). `is_open` suma `and is_upcoming(event)`; `create` usa `current_edition`.
- [ ] Run: `pytest tests -k dinner -q` → Expected: todo pasa.
- [ ] Commit `feat(magnolia): ediciones de la cena (actual, lista y copia)`.

### Task 3: API pública y admin

**Files:**
- Modify: `backend/app/routes/dinner_public.py`, `backend/app/routes/dinner_admin.py`, `backend/app/services/dinner/admin.py` (`update_event`, `event_detail`)
- Test: `backend/tests/test_dinner_editions.py`, `backend/tests/test_dinner_admin_api.py`

**Interfaces:**
- Consumes: Task 2.
- Produces:
  - Público `GET /api/public/dinner/<series>` → edición actual; `event_dict` suma `upcoming: bool`. `POST /<series>/reservations` igual que hoy (ya resuelve en `create`).
  - Admin `GET /api/v1/dinner/series/<series>/editions` → `list_editions`; `POST` mismo path `{event_date}` → 201 con `event_detail` de la nueva.
  - `event_detail` suma `series` y `event_date`.
  - `update_event` con `event_date` llama `check_date_free(event.series, value, exclude_id=event.id)`.

- [ ] Tests (fallan): `test_public_event_resolves_current_edition` (dos ediciones, `GET /api/public/dinner/magnolia` con fecha de hoy mockeada en 12/12 → `event_date == '2027-01-15'`, `upcoming` True; con hoy 1/2/2027 → `upcoming` False); `test_admin_editions_list_and_create` (POST 201 slug nuevo, GET lista 2 con `is_current`; sin permiso Eventos → 403); en `test_event_date_is_editable` agregar: con otra edición el 15/1, mover a `'2027-01-15'` → 400.
- [ ] Run → FAIL. Implementar. Run `pytest tests -k dinner -q` → todo pasa.
- [ ] Commit `feat(magnolia): rutas de ediciones y edición actual en la landing`.

### Task 4: Landing sin fecha próxima

**Files:**
- Modify: `menu-site/src/magnolia/MagnoliaApp.jsx`

- [ ] Nuevo estado `NoNextDate` (mismo estilo que `Closed`, badge "PRÓXIMAMENTE", título "Dos cocinas, una misma mesa", texto "Pronto anunciamos la próxima fecha. Seguinos en Instagram para enterarte."); en `MagnoliaApp`, antes de `Closed`: `if (!event.upcoming) return <Shell event={event}><NoNextDate /></Shell>`.
- [ ] Run: `cd menu-site && npx vitest run && npm run build` → Expected: pasa y compila.
- [ ] Commit `feat(magnolia): landing sin fecha próxima`.

### Task 5: Galia — selector de fecha y "Nueva fecha"

**Files:**
- Modify: `frontend/src/services/dinnerService.js`, `frontend/src/components/dinner/dinnerUtils.js`, `frontend/src/pages/CenaMagnolia.jsx`, `SummaryTab.jsx`, `KitchenTab.jsx`, `ReservationsTab.jsx`, `MenuTab.jsx`

**Interfaces:**
- Produces: `SERIES = 'magnolia'`; `dinnerService.listEditions()`, `createEdition(eventDate)`, y las de evento con slug primero: `getEvent(slug)`, `updateEvent(slug, body)`, `kitchen(slug, slotId)`, `listReservations(slug, filters)`, `createOption(slug, body)`. `dinnerKeys.event(slug)`, `kitchen(slug, slotId)`, `reservations(slug, filters)`, `editions`; `dinnerKeys.all` sigue siendo el prefijo de todo.
- Las pestañas usan `event.slug`.

- [ ] `CenaMagnolia`: query de ediciones; `selectedSlug` arranca en la `is_current`; `<select>` con `vie 11/12 · actual` (día corto + dd/mm, sufijo " · actual" en la actual); botón "Nueva fecha" abre `<input type="date">` + "Crear"; al crear selecciona la nueva y muestra el error del backend con `ErrorText`.
- [ ] Run: `cd frontend && npx vitest run src/components/dinner && npm run build` → Expected: pasa y compila.
- [ ] Prueba local (launch.json `magnolia-backend`, `magnolia-frontend`, `magnolia-carta`): crear "Nueva fecha" 15/1/2027 → selector la muestra, Menú trae los platos copiados, Reservas vacía; volver al 11/12 → reservas originales; landing sigue en 11/12. Mover la fecha de la nueva al 11/12 → error "Ya hay una cena ese día".
- [ ] Commit `feat(magnolia): elegir y crear fechas de la cena en Galia`.

### Task 6: Cierre
- [ ] `pytest tests -q` completo del backend → Expected: sin fallas nuevas.
- [ ] Actualizar el cuerpo del PR #81 (título "Cena Magnolia: varias fechas") con migración c4a0 y la prueba local; push.
