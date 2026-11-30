# Cena Magnolia — Reservas con seña Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Landing pública `/magnolia` para reservar la cena pop-up del 11/12 con elección por comensal, cupos por horario, seña del 50% por Mercado Pago Checkout Pro, mail de confirmación, pantalla interna de reservas/cocina/menú y aplicación de la seña en el POS.

**Architecture:** Backend Flask con un paquete nuevo `app/services/dinner/` (precios, cupos, reservas, mails, POS) y tres blueprints (público, admin, POS). Los datos de la cena viven en tablas nuevas cargadas por la migración. La landing es una entrada más de `menu-site`. La seña se aplica en el POS como `PosPayment` fuera de toda caja (`cash_session_id = NULL`).

**Tech Stack:** Flask + SQLAlchemy + Flask-Migrate + pytest (SQLite y Postgres en CI); React/Vite (frontend Galia y menu-site) + vitest; Mercado Pago REST (`/checkout/preferences`, `/v1/payments`); `smtplib` (Gmail).

**Spec:** `docs/superpowers/specs/2026-11-30-cena-magnolia-reservas-design.md`

## Global Constraints

- Fecha de la cena: 2026-12-11. Horarios 20:30, 21:00, 21:30, 22:00 con cupo 15 c/u; tope total 50.
- Precio menú $55.000 por comensal; maridaje +$15.000 por comensal; seña 50%; apartado 15 minutos.
- Total = comensales × 55000 + comensales_con_maridaje × 15000. Seña = ceil(total × 50 / 100) a peso entero.
- Pasos incluidos (se muestran, no se eligen): bebida, postre (se elige en la cena), café, agua libre.
- Contacto: nombre, mail y teléfono obligatorios. Por comensal: entrada, principal, maridaje, sin TACC, vegetariano, alergias (texto opcional).
- Ningún precio, cupo, horario, porcentaje o plato en el código: todo en la base (la migración inserta los valores).
- Destructivo = lógico: cancelaciones con quién/cuándo/motivo; opciones usadas se desactivan, no se borran.
- El monto se calcula siempre en el backend; una reserva se confirma solo con un pago consultado a la API de MP (`status == 'approved'` y monto == seña).
- Permiso nuevo `Eventos` (solo rol admin en la migración). POS: `POS` o `Cobrar`, como los vouchers.
- Textos de UI en español rioplatense. Estilo menu-site: Anton + DM Sans, clases `bg-cream`, `text-plum-dark` existentes.
- Variables de entorno nuevas (en `render.yaml` con `sync: false`): `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `CARTA_SITE_URL`, `BACKEND_PUBLIC_URL`.
- Migración nueva `c1a0_dinner_reservations` con `down_revision = 'c0a0_fudo_sales_in_cash'`.

## Decisiones de plan (ajustes menores al spec)

- La confirmación por aviso usa un endpoint público propio `POST /api/public/dinner/mp-notify` como `notification_url` de la preferencia (no exige firma porque siempre re-consulta el pago a MP). El webhook firmado existente no se toca.
- El arqueo no muestra una línea "Señas aplicadas": como el pago de seña no pertenece a ninguna caja, el arqueo no lo espera y la diferencia cierra sola.
- El medio de pago "Seña online (Mercado Pago)" se crea **inactivo** (`is_active=False`) para que no aparezca en el modal de cobro ni en el arqueo; solo lo usa el servicio de seña. `is_mercadopago=False` (la seña se concilia por la reserva, no como pago del día de la cena); `invoiced_externally=True`, igual que los demás medios de MP.

## Review Focus

1. Doble toque en "Pagar seña" (o reintento por red) → no crea dos reservas que aparten el doble de lugares: el POST lleva `client_request_id` y devuelve la misma reserva. Test en Task 4.
2. Mail/teléfono con espacios, mayúsculas o `+54 9 ...` → se normalizan (trim, mail en minúsculas, teléfono solo dígitos y `+`, 8–15 dígitos) en vez de rechazar. Test en Task 4.
3. Pago aprobado por un monto distinto de la seña → no confirma; queda `pendiente` con `mp_payment_id` y aparece en Galia como "pago con monto distinto". Test en Task 4.
4. Volver de MP antes de que llegue el aviso → la consulta por código sincroniza con MP por `external_reference` y confirma. Test en Task 6.
5. Vencimiento del link en MP con zona horaria → `expiration_date_to` en ISO con `-03:00` igual a `hold_expires_at`. Test en Task 3.

---

### Task 1: Modelos, migración y datos de la cena

**Files:**
- Create: `backend/app/models/dinner.py`
- Modify: `backend/app/models/__init__.py` (importar los modelos nuevos)
- Create: `backend/migrations/versions/c1a0_dinner_reservations.py`
- Test: `backend/tests/test_dinner_models.py`, `backend/tests/dinner_helpers.py`

**Interfaces:**
- Produces (modelos, `app.models.dinner`):
  - `DinnerEvent(id, slug, name, description, event_date: Date, includes: JSON list[str], drink_description, address, menu_price: Numeric(12,2), pairing_price, deposit_percent: Integer, total_capacity: Integer, hold_minutes: Integer, reservations_open: Boolean, reservations_close_at: DateTime|None, deposit_payment_method_id FK payment_methods, updated_at, updated_by)`; relaciones `slots`, `options`.
  - `DinnerSlot(id, event_id, label: String(5) '20:30', capacity, position)`.
  - `DinnerOption(id, event_id, course: 'entrada'|'principal', name, description, position, is_active)`.
  - `DinnerReservation(id, event_id, slot_id, code: String(12) unique, client_request_id: String(64) unique nullable, name, email, phone, guests_count, total, deposit, status: 'pendiente'|'confirmada'|'vencida'|'cancelada'|'pagada_sin_lugar', hold_expires_at, mp_preference_id, init_point, mp_payment_id, mp_payment_status, paid_amount, paid_at, email_sent_at, email_error, applied_payment_id FK pos_payments nullable, cancelled_at, cancelled_by, cancel_reason, created_at)`; relación `guests` ordenada por `position`.
  - `DinnerGuest(id, reservation_id, position, starter_option_id, main_option_id, pairing, gluten_free, vegetarian, allergies: String(255)|None)`.
  - `DinnerChangeLog(id, event_id, user_id, action: String(40), detail: JSON, created_at)`.
- Produces (helpers de test): `dinner_helpers.make_event(capacity=50, slot_capacity=15) -> DinnerEvent` (con 2 entradas y 2 principales activas y `reservations_open=True`), `guests_payload(n, pairing=0) -> list[dict]`.

- [ ] **Step 1: Write the failing tests** — `test_dinner_models.py`:
  - `test_event_with_slots_and_options` — `make_event()` tiene 4 slots con labels `['20:30','21:00','21:30','22:00']`, capacidad 15, y `menu_price == Decimal('55000')`.
  - `test_reservation_code_unique` — dos reservas con el mismo `code` → `IntegrityError`.
  - `test_guests_ordered_by_position`.
- [ ] **Step 2: Run** `cd backend && pytest tests/test_dinner_models.py -v` → FAIL (módulo no existe).
- [ ] **Step 3: Implement models** siguiendo el estilo de `app/models/vouchers.py`.
- [ ] **Step 4: Write the migration** `c1a0_dinner_reservations` (patrón de `b9a0_vouchers.py`): crea las 6 tablas; inserta el módulo `('Eventos', 'Eventos', 'Reservas de la cena Magnolia')` + `role_permissions` para `admin`; inserta `PaymentMethod(name='Seña online (Mercado Pago)', kind='other', is_active=False, invoiced_externally=True, is_mercadopago=False, position=99)`; inserta el evento `slug='magnolia'`, `name='Magnolia Cocina × Galia'`, `event_date=2026-12-11`, `includes=['Bebida','Postre (se elige en la cena)','Café','Agua libre']`, `menu_price=55000`, `pairing_price=15000`, `deposit_percent=50`, `total_capacity=50`, `hold_minutes=15`, `reservations_open=False`, `deposit_payment_method_id` = el medio recién creado, y los 4 slots con capacidad 15. Sin opciones de menú (se cargan desde Galia). `downgrade` borra todo lo insertado y las tablas.
- [ ] **Step 5: Run** `pytest tests/test_dinner_models.py tests/test_migration_chain.py -v` → PASS.
- [ ] **Step 6: Commit** `feat(magnolia): modelos, migración y datos de la cena`.

### Task 2: Precios y cupos

**Files:**
- Create: `backend/app/services/dinner/__init__.py`, `errors.py`, `pricing.py`, `capacity.py`
- Test: `backend/tests/test_dinner_pricing.py`, `backend/tests/test_dinner_capacity.py`

**Interfaces:**
- Produces:
  - `errors.DinnerError(message, status=400, **extra)` (mismo shape que `PosError`).
  - `pricing.totals(event, guests: list[dict]) -> tuple[Decimal total, Decimal deposit]`; cada guest tiene `pairing: bool`.
  - `capacity.expire_holds(event, now=None) -> int` (pasa a `vencida` las `pendiente` con `hold_expires_at <= now`; no hace commit).
  - `capacity.availability(event, now=None) -> dict` = `{'total_free': int, 'slots': [{'id', 'label', 'free'}]}`; ocupan las `confirmada` y las `pendiente` con hold vigente; `free = min(slot.capacity - usados_slot, total_free)` y nunca < 0.
  - `capacity.lock_event(event_id) -> DinnerEvent` (`with_for_update().populate_existing()`).

- [ ] **Step 1: Failing tests** —
  - `test_totals_two_guests_one_pairing` → `(Decimal('125000'), Decimal('62500'))`.
  - `test_deposit_rounds_up_to_peso` — evento con `menu_price=55001`, 1 comensal → seña `27501`.
  - `test_slot_free_counts_confirmed_and_live_holds` — slot 20:30 con 10 confirmados y 3 en hold vigente → free 2.
  - `test_expired_holds_release_seats` — hold vencido → `expire_holds` lo pasa a `vencida` y free vuelve a 15.
  - `test_total_cap_limits_slots` — 3 slots con 15 confirmados (45) → los demás muestran free 5.
- [ ] **Step 2: Run** `pytest tests/test_dinner_pricing.py tests/test_dinner_capacity.py -v` → FAIL.
- [ ] **Step 3: Implement** `pricing.py` y `capacity.py`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): precios y cupos`.

### Task 3: Cliente de Mercado Pago para Checkout Pro

**Files:**
- Modify: `backend/app/services/mercadopago/client.py`, `backend/app/services/mercadopago/fake.py`
- Create: `backend/app/services/dinner/checkout.py`
- Test: `backend/tests/test_dinner_checkout.py`

**Interfaces:**
- Produces:
  - `MpClient.create_preference(body: dict, idempotency_key: str) -> dict` (`POST /checkout/preferences`), `MpClient.get_payment(payment_id) -> dict` (`GET /v1/payments/{id}`), `MpClient.search_payments_by_reference(reference: str) -> list[dict]` (`GET /v1/payments/search?external_reference=...&sort=date_created&criteria=desc`, devuelve `results`).
  - `FakeMercadoPago` con los mismos tres métodos; `create_preference` guarda el body y devuelve `{'id': 'pref-N', 'init_point': body['back_urls']['success'] + '&fake_pref=pref-N'}`; `FakeMercadoPago.pay_preference(preference_id, status='approved', amount=None) -> dict` crea un pago con `external_reference` de la preferencia.
  - `checkout.preference_body(reservation, event) -> dict`: un ítem `title=f"Seña {event.name} — {n} comensales"`, `quantity=1`, `unit_price=float(deposit)`, `currency_id='ARS'`; `external_reference=reservation.code`; `payer={'name', 'email'}`; `back_urls` success/pending/failure = `f"{CARTA_SITE_URL}/magnolia?reserva={code}"`; `auto_return='approved'`; `notification_url=f"{BACKEND_PUBLIC_URL}/api/public/dinner/mp-notify"`; `expires=True`; `expiration_date_to` = `hold_expires_at` en hora Argentina con offset `-03:00` (ISO, milisegundos `.000`).
  - `checkout.create_preference(reservation, event) -> tuple[str pref_id, str init_point]` (usa `get_client(get_settings())`, idempotency key `f"dinner-{code}"`).

- [ ] **Step 1: Failing tests** —
  - `test_preference_body_amount_and_reference` — seña 62500 → `unit_price == 62500.0`, `external_reference == code`.
  - `test_preference_expiration_matches_hold_in_argentina_time` — hold `2026-12-01 15:15:00` UTC → `expiration_date_to == '2026-12-01T12:15:00.000-03:00'`.
  - `test_fake_preference_and_payment_roundtrip` — `create_preference` + `pay_preference` → `search_payments_by_reference(code)[0]['status'] == 'approved'`.
- [ ] **Step 2: Run** `pytest tests/test_dinner_checkout.py -v` → FAIL.
- [ ] **Step 3: Implement** los métodos del cliente, el fake y `checkout.py`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): preferencias de Checkout Pro`.

### Task 4: Servicio de reservas (crear, confirmar, pago tardío)

**Files:**
- Create: `backend/app/services/dinner/reservations.py`, `backend/app/services/dinner/codes.py`
- Test: `backend/tests/test_dinner_reservations.py`

**Interfaces:**
- Consumes: Task 2 (`totals`, `availability`, `lock_event`, `expire_holds`), Task 3 (`create_preference`).
- Produces:
  - `codes.new_code() -> str` — `'MAG-'` + 6 caracteres de `'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'` con `secrets`.
  - `reservations.create(event_slug: str, payload: dict) -> DinnerReservation` — payload: `name, email, phone, slot_id, guests: [{starter_option_id, main_option_id, pairing, gluten_free, vegetarian, allergies}], client_request_id`. Valida (reservas abiertas y antes de `reservations_close_at`; opciones activas del curso correcto; 1 ≤ guests ≤ free del slot), normaliza contacto, calcula totales, crea `pendiente` con hold, commitea y luego crea la preferencia (si MP falla: la reserva pasa a `vencida` y lanza `DinnerError('No pudimos generar el pago, probá de nuevo', 502)`). Sin lugar → `DinnerError(..., 409, availability=...)`. Mismo `client_request_id` → devuelve la reserva existente.
  - `reservations.apply_payment(payment: dict) -> DinnerReservation|None` — busca por `external_reference`; idempotente por `mp_payment_id`; si `approved` y monto == seña: `confirmada` (si el hold venció, re-chequea lugar en su slot y en el total con lock; sin lugar → `pagada_sin_lugar`); si monto distinto → queda `pendiente` con `mp_payment_id`/`paid_amount` guardados. Guarda `mp_payment_status`, `paid_at`. Tras confirmar llama `emails.send_confirmation(reservation)` (Task 5; en esta task, un stub que no hace nada).
  - `reservations.sync_from_mp(reservation) -> DinnerReservation` — si `pendiente`, busca pagos por `external_reference` y aplica el primero `approved`.
  - `reservations.by_code(code) -> DinnerReservation` (404 si no existe).
  - `reservations.public_dict(reservation) -> dict` (código, estado, horario, comensales con nombres de platos, total, seña, saldo; sin mail/teléfono).

- [ ] **Step 1: Failing tests** —
  - `test_create_pending_with_hold_and_preference` — estado `pendiente`, `hold_expires_at ≈ now+15min`, `init_point` no vacío, total 125000/seña 62500 para 2 comensales con 1 maridaje.
  - `test_create_rejects_when_slot_full` → 409 con `availability`.
  - `test_create_is_idempotent_by_client_request_id` — dos llamadas → mismo id, slot con un solo apartado.
  - `test_create_normalizes_contact` — `' Ana@Mail.COM '` → `'ana@mail.com'`; `'+54 9 11 5555-1234'` → `'+5491155551234'`; teléfono con 5 dígitos → 400.
  - `test_create_rejects_inactive_or_wrong_course_option` → 400.
  - `test_create_rejects_when_closed` — `reservations_open=False` → 409 `'Las reservas están cerradas'`.
  - `test_apply_payment_confirms` / `test_apply_payment_twice_is_noop`.
  - `test_apply_payment_wrong_amount_keeps_pending`.
  - `test_late_payment_confirms_if_room` / `test_late_payment_without_room_marks_pagada_sin_lugar`.
  - `test_apply_payment_rejected_keeps_pending`.
- [ ] **Step 2: Run** `pytest tests/test_dinner_reservations.py -v` → FAIL.
- [ ] **Step 3: Implement** `codes.py` y `reservations.py`.
- [ ] **Step 4: Run** → PASS. Además `pytest tests/test_dinner_concurrency_pg.py` (Step 4b) con el patrón de `test_mp_concurrency_pg.py`: 2 hilos reservando los últimos 10 lugares de un slot con 8 comensales cada uno → una sola `pendiente`. Se saltea sin Postgres, como los demás `_pg`.
- [ ] **Step 5: Commit** `feat(magnolia): reservas con apartado y confirmación por pago`.

### Task 5: Mail de confirmación por Gmail

**Files:**
- Create: `backend/app/services/mailer.py`, `backend/app/services/dinner/emails.py`, `backend/app/templates/dinner/confirmation.html`
- Modify: `backend/app/services/dinner/reservations.py` (llamar al envío real), `render.yaml` (vars SMTP)
- Test: `backend/tests/test_dinner_emails.py`

**Interfaces:**
- Produces:
  - `mailer.configured() -> bool`; `mailer.send_mail(to: str, subject: str, html: str, text: str) -> None` (SMTP con STARTTLS usando `SMTP_HOST`, `SMTP_PORT` default 587, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` default `f"Galia Café <{SMTP_USER}>"`; lanza `MailError` si falla).
  - `emails.send_confirmation(reservation, force=False) -> bool` — no reenvía si `email_sent_at` y no `force`; sin config → loguea, guarda `email_error='SMTP sin configurar'`, devuelve False; error → guarda `email_error`, devuelve False; éxito → `email_sent_at`, limpia `email_error`. Nunca cambia el estado de la reserva. Asunto: `f"Tu reserva para {event.name} está confirmada — {code}"`. Cuerpo (HTML + texto): código, fecha "viernes 11 de diciembre", horario, dirección, detalle por comensal (entrada, principal, maridaje, sin TACC, vegetariano, alergias), pasos incluidos, total, seña pagada, saldo a pagar en la cena, "el postre se elige en la cena".

- [ ] **Step 1: Failing tests** (monkeypatch de `smtplib.SMTP` con un fake que guarda mensajes) —
  - `test_confirmation_sent_once` — dos llamadas → un mensaje; `email_sent_at` seteado.
  - `test_confirmation_contents` — el texto contiene el código, `'21:00'`, `'$62.500'` y `'$62.500'` de saldo para el caso 125000/62500.
  - `test_without_smtp_config_does_not_fail`.
  - `test_smtp_error_keeps_reservation_confirmed`.
  - `test_apply_payment_sends_email` (integración con Task 4).
- [ ] **Step 2: Run** `pytest tests/test_dinner_emails.py -v` → FAIL.
- [ ] **Step 3: Implement** mailer, plantilla (Jinja `render_template`) y `emails.py`; reemplazar el stub; agregar vars a `render.yaml` (`galia-backend`, `sync: false`).
- [ ] **Step 4: Run** `pytest tests/test_dinner_emails.py tests/test_dinner_reservations.py -v` → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): mail de confirmación desde Gmail`.

### Task 6: API pública

**Files:**
- Create: `backend/app/routes/dinner_public.py`
- Modify: `backend/app/__init__.py` (registrar), `backend/tests/test_route_access_coverage.py` (whitelist), `render.yaml` (`CARTA_SITE_URL`, `BACKEND_PUBLIC_URL`; agregar `https://galia-carta.onrender.com` ya está en CORS)
- Test: `backend/tests/test_dinner_public_api.py`

**Interfaces:**
- Consumes: Task 2, Task 4.
- Produces (blueprint `dinner_public`, prefijo `/api/public/dinner`):
  - `GET /<slug>` → `event_info`: nombre, descripción, fecha, dirección, `includes`, `drink_description`, precios, `deposit_percent`, `hold_minutes`, `reservations_open` (false si cerradas o sin al menos 1 entrada y 1 principal activas), opciones activas por curso, `availability`. `rate_limit(60)`.
  - `POST /<slug>/reservations` → 201 `{'code', 'init_point', 'reservation': public_dict}`. `rate_limit(10)`.
  - `GET /reservations/<code>` → `sync_from_mp` si `pendiente` y luego `public_dict`. `rate_limit(30)`.
  - `POST /mp-notify` → toma `data.id` (query o body) si `type`/`topic` es `payment`, hace `get_payment` y `apply_payment`; siempre 200 salvo error inesperado (log). `rate_limit(120)`.
  - Endpoints agregados a `PUBLIC_ENDPOINTS`: `dinner_public.event_info`, `dinner_public.create_reservation`, `dinner_public.reservation_status`, `dinner_public.mp_notify`.

- [ ] **Step 1: Failing tests** —
  - `test_event_info_hides_closed_without_options` — sin opciones → `reservations_open` false.
  - `test_create_and_status_flow` — POST 201; `GET /reservations/<code>` `pendiente`; `FakeMercadoPago.pay_preference(...)`; GET de nuevo → `confirmada` (sin aviso: Review Focus 4).
  - `test_mp_notify_confirms` — POST `/mp-notify?type=payment&data.id=<id>` → reserva `confirmada`.
  - `test_mp_notify_unknown_payment_returns_200`.
  - `test_status_does_not_leak_contact` — la respuesta no tiene `email` ni `phone`.
  - `test_route_access_coverage.py` sigue en verde.
- [ ] **Step 2: Run** `pytest tests/test_dinner_public_api.py tests/test_route_access_coverage.py -v` → FAIL.
- [ ] **Step 3: Implement** blueprint, registro y whitelist.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): API pública de reservas`.

### Task 7: API interna (módulo Eventos)

**Files:**
- Create: `backend/app/services/dinner/admin.py`, `backend/app/routes/dinner_admin.py`
- Modify: `backend/app/__init__.py`
- Test: `backend/tests/test_dinner_admin_api.py`

**Interfaces:**
- Produces (blueprint `dinner_admin`, prefijo `/api/v1/dinner`, guard `token_required(module_required('Eventos'))`):
  - `GET /events/<slug>` → evento completo + opciones (activas e inactivas) + `availability` + `summary` = `{'confirmed_seats', 'held_seats', 'free_seats', 'deposits_paid', 'by_slot': [...]}`.
  - `GET /events/<slug>/kitchen` → solo confirmadas: por slot y total, `{'starters': [{name, count}], 'mains': [...], 'pairings', 'gluten_free', 'vegetarian', 'allergies': [{code, guest_position, text}]}`.
  - `GET /events/<slug>/reservations?status=&slot_id=` → lista con contacto, comensales, estado, seña, saldo, `applied_sale_number`, `email_sent_at`, `email_error`, y flags `wrong_amount` (pendiente con `paid_amount` ≠ seña).
  - `POST /reservations/<id>/cancel {reason}` → `cancelada` con quién/cuándo/motivo (motivo obligatorio; no se puede si la seña ya está aplicada en el POS).
  - `POST /reservations/<id>/resend-email` → `send_confirmation(force=True)`; solo `confirmada`.
  - `PUT /events/<slug> {description, drink_description, address, reservations_open, reservations_close_at}` → abrir exige ≥1 entrada y ≥1 principal activas (`409 'Cargá al menos una entrada y un principal antes de abrir'`).
  - `POST /events/<slug>/options {course, name, description, position}` / `PUT /options/<id> {name, description, position, is_active}` / `DELETE /options/<id>` (si alguna reserva la usa → 409 y se sugiere desactivar).
  - Cada escritura agrega `DinnerChangeLog(action, detail)`.

- [ ] **Step 1: Failing tests** —
  - `test_requires_eventos_permission` — empleado → 403; admin → 200.
  - `test_kitchen_counts_only_confirmed` — 1 confirmada (2 comensales: 1 sin TACC, 1 vegetariano con alergia "nueces") + 1 pendiente → `gluten_free == 1`, `vegetarian == 1`, alergias con 1 ítem.
  - `test_cannot_open_without_options` / `test_open_with_options`.
  - `test_delete_used_option_conflicts`.
  - `test_cancel_requires_reason_and_frees_seats`.
  - `test_changes_are_logged`.
- [ ] **Step 2: Run** `pytest tests/test_dinner_admin_api.py -v` → FAIL.
- [ ] **Step 3: Implement** servicio y blueprint.
- [ ] **Step 4: Run** → PASS (incluye `test_route_access_coverage.py`).
- [ ] **Step 5: Commit** `feat(magnolia): API interna de reservas, cocina y menú`.

### Task 8: Seña en el POS

**Files:**
- Create: `backend/app/services/dinner/pos_deposit.py`, `backend/app/routes/dinner_pos.py`
- Modify: `backend/app/services/pos/payment_service.py` (extraer `append_payment` y hook de anulación), `backend/app/__init__.py`
- Test: `backend/tests/test_dinner_pos_deposit.py`

**Interfaces:**
- Produces:
  - `payment_service.append_payment(user, sale, method, amount, *, cash_session_id, mp_payment_id=None) -> PosPayment` — lo que hoy hace `add_payment` después de validar (crear `PosPayment`, `recalc`, audit `payment_added`, cerrar si se pagó todo). `add_payment` pasa a usarla sin cambiar su comportamiento.
  - En `cancel_payment`: si el pago es una seña (`DinnerReservation.applied_payment_id == payment.id`), `cancel_cash_session_id` queda `None` y se llama `pos_deposit.release(payment)` (vuelve `applied_payment_id` a `None`).
  - `pos_deposit.search(q: str) -> list[dict]` — confirmadas sin aplicar, por código, nombre o teléfono (máx. 10).
  - `pos_deposit.apply(user, sale_id, reservation_id) -> PosSale` — `load_sale` con lock; venta en `billing` (o mostrador abierto, igual que `add_payment`); seña ≤ saldo (`'La seña supera el saldo de la venta'`); reserva `confirmada` y no aplicada; `append_payment(..., method=evento.deposit_payment_method, cash_session_id=None, mp_payment_id=reserva.mp_payment_id)`; guarda `applied_payment_id`; commit.
  - Blueprint `dinner_pos` (`/api/v1/dinner/pos`, `module_required('POS', 'Cobrar')`): `GET /reservations?q=`, `POST /sales/<sale_id>/deposit {reservation_id}`.

- [ ] **Step 1: Failing tests** (con `pos_helpers`/`cash_helpers`) —
  - `test_apply_deposit_adds_payment_outside_cash_session` — caja abierta; pago con `cash_session_id is None`; `sale.balance` baja en la seña.
  - `test_deposit_not_expected_in_cash_summary` — `session_summary` no tiene línea del medio de seña y `turn_total` no la incluye.
  - `test_deposit_applies_once` → segundo apply 409.
  - `test_deposit_greater_than_balance_rejected`.
  - `test_cancel_deposit_payment_releases_reservation` — anular el pago → reserva aplicable de nuevo y `cancel_cash_session_id is None`.
  - `test_add_payment_unchanged` — los tests existentes `tests/test_pos_*.py` siguen en verde.
- [ ] **Step 2: Run** `pytest tests/test_dinner_pos_deposit.py -v` → FAIL.
- [ ] **Step 3: Implement** refactor, servicio y blueprint.
- [ ] **Step 4: Run** `pytest tests/test_dinner_pos_deposit.py tests/ -k "pos or cash or fudo_cash" -q` → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): aplicar la seña de la reserva en el POS`.

### Task 9: Conciliación reconoce las señas

**Files:**
- Modify: `backend/app/services/mercadopago/reconciliation_service.py` (`day`)
- Test: `backend/tests/test_mp_reconciliation.py` (casos nuevos)

**Interfaces:**
- Un movimiento sin pago de Galia cuyo `external_reference` es el código de una `DinnerReservation` va a `matched` con `payment=None` y `reservation={'code', 'name', 'status', 'deposit'}` (clave nueva en `_matched_row`, `None` en el resto). Diferencia = monto del movimiento − seña.

- [ ] **Step 1: Failing test** `test_dinner_deposit_movement_is_matched` — movimiento con `external_reference='MAG-ABC234'` y reserva confirmada → no aparece en `only_mp`, aparece en `matched` con `reservation.code`.
- [ ] **Step 2: Run** `pytest tests/test_mp_reconciliation.py -v` → FAIL.
- [ ] **Step 3: Implement.** En el frontend de conciliación, mostrar "Seña Cena Magnolia — <código>" cuando `reservation` viene (buscar el componente que renderiza `matched` en `frontend/src` con `grep -rn "only_mp" frontend/src`).
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): conciliación de señas de reservas`.

### Task 10: Pantalla "Cena Magnolia" en Galia

**Files:**
- Create: `frontend/src/pages/CenaMagnolia.jsx`, `frontend/src/components/dinner/{SummaryTab,KitchenTab,ReservationsTab,MenuTab}.jsx`, `frontend/src/components/dinner/dinnerUtils.js` (+ `dinnerUtils.test.js`), `frontend/src/services/dinnerService.js`
- Modify: `frontend/src/App.jsx` (ruta `/cena-magnolia` con `RoleProtectedRoute moduleName="Eventos"`), `frontend/src/components/layout/Sidebar.jsx` (ítem "Cena Magnolia", `module: 'Eventos'`)

**Interfaces:**
- Consumes: endpoints de Task 7 (vía `dinnerService` con el patrón de `voucherService.js`).
- Produces: `dinnerUtils.formatMoney(n) -> '$62.500'`, `dinnerUtils.statusLabel(status) -> string` ('Pendiente', 'Confirmada', 'Vencida', 'Cancelada', 'Pagada sin lugar').

- [ ] **Step 1: Failing test** `dinnerUtils.test.js` — `formatMoney(62500) === '$62.500'`; `statusLabel('pagada_sin_lugar') === 'Pagada sin lugar'`.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/dinner` → FAIL.
- [ ] **Step 3: Implement** la página con 4 pestañas: **Resumen** (ocupación por horario y total, señas cobradas, botón Abrir/Cerrar reservas con el error del backend si faltan platos); **Cocina** (porciones por plato, maridajes, sin TACC, vegetarianos y alergias, filtro por horario); **Reservas** (tabla con filtros de estado/horario, detalle por comensal, destacadas `pagada_sin_lugar` y `wrong_amount`, Cancelar con motivo, Reenviar mail, aviso si `email_error`); **Menú** (alta/edición/desactivación de entradas y principales, descripción de la bebida, dirección y texto de presentación).
- [ ] **Step 4: Run** `npx vitest run && npm run build` → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): pantalla de reservas, cocina y menú en Galia`.

### Task 11: Seña en el panel de venta del POS

**Files:**
- Create: `frontend/src/pos/modals/DinnerDepositModal.jsx`
- Modify: `frontend/src/pos/api/posApi.js` (`searchDinnerReservations(q)`, `applyDinnerDeposit(saleId, reservationId)`), `frontend/src/pos/sale/SalePanel.jsx` (chip "Seña de reserva" visible para quien puede cobrar, junto a las acciones de cobro), `frontend/src/pos/utils/permissions.js` si hace falta una clave `dinnerDeposit: pos || has('Cobrar')` (+ test en `permissions.test.js`)

- [ ] **Step 1: Failing test** en `permissions.test.js`: `dinnerDeposit` true con `Cobrar` sin `POS`.
- [ ] **Step 2: Run** `npx vitest run src/pos/utils` → FAIL.
- [ ] **Step 3: Implement** el modal: buscador (código, nombre o teléfono) → lista con horario, comensales y seña → "Aplicar seña" → refresca la venta; muestra el error del backend (saldo menor, ya aplicada).
- [ ] **Step 4: Run** `npx vitest run && npm run build` → PASS.
- [ ] **Step 5: Commit** `feat(magnolia): aplicar seña desde el panel de venta`.

### Task 12: Landing `/magnolia`

**Files:**
- Create: `menu-site/magnolia.html`, `menu-site/src/magnolia/{main.jsx,MagnoliaApp.jsx,api.js,pricing.js,pricing.test.js,form.js,form.test.js}`, componentes en `menu-site/src/magnolia/components/`
- Modify: `menu-site/vite.config.js` (entrada `magnolia`), `render.yaml` (rewrite `/magnolia` → `/magnolia.html` en `galia-carta`)

**Interfaces:**
- Consumes: API pública (Task 6). `api.js` con el patrón de `cafecitos/api.js` (`apiBase` → `${VITE_API_URL}/api/public/dinner`).
- Produces: `pricing.estimate(event, guests) -> {total, deposit}` (misma fórmula que el backend, solo para mostrar); `form.validate(state, event) -> {[field]: message}`; `form.newRequestId()`.

- [ ] **Step 1: Failing tests** — `pricing.test.js`: 2 comensales/1 maridaje → `{total: 125000, deposit: 62500}`; `form.test.js`: falta teléfono → error en `phone`; comensal sin principal → error en `guests.0.main`; más comensales que lugares del horario → error en `guests_count`.
- [ ] **Step 2: Run** `cd menu-site && npx vitest run src/magnolia` → FAIL.
- [ ] **Step 3: Implement** la landing, mobile-first: encabezado "Magnolia Cocina × Galia", fecha, dirección, menú por pasos (entradas y principales con descripción; incluidos), precio y maridaje, lugares libres. Formulario: nombre, mail, teléfono → horario (botones con lugares libres; llenos deshabilitados) → cantidad (tope = libres del horario) → tarjeta por comensal (entrada, principal, maridaje +$15.000, sin TACC, vegetariano, alergias) → total, seña y "Pagar seña con Mercado Pago" (genera `client_request_id` una vez por intento y redirige a `init_point`). Estados: "Próximamente" (`reservations_open` false), "Agotado" (`total_free == 0`), error 409 (refresca lugares y avisa), vuelta con `?reserva=` (consulta cada 3 s hasta 30 s: confirmada → pantalla con código y detalle; pendiente → "Estamos esperando la confirmación de Mercado Pago"; vencida → "El tiempo para pagar venció" + volver a reservar).
- [ ] **Step 4: Run** `npx vitest run && npm run build` → PASS (genera `dist/magnolia.html`).
- [ ] **Step 5: Commit** `feat(magnolia): landing de reservas`.

### Task 13: Prueba del flujo real

- [ ] **Step 1:** Backend local con SQLite y `MP_FAKE=1`; cargar 2 entradas y 2 principales desde la pantalla de Galia y abrir reservas.
- [ ] **Step 2:** En `menu-site` (`npm run dev`), reservar 2 comensales (1 con maridaje, 1 sin TACC), seguir el `init_point` falso, simular el pago (`FakeMercadoPago.pay_preference` vía un endpoint de desarrollo solo con `MP_FAKE=1`, o desde un shell de Flask) y verificar la pantalla de confirmación.
- [ ] **Step 3:** Verificar en Galia: Resumen, Cocina (1 sin TACC, 1 maridaje), Reservas; en el POS, abrir una mesa por 125.000, aplicar la seña y cobrar el saldo; cerrar caja y ver que el arqueo no espera la seña.
- [ ] **Step 4:** Probar el mail con un Gmail real (contraseña de aplicación) si el usuario la habilita; si no, dejarlo dicho en el PR.
- [ ] **Step 5:** Si hay credenciales de prueba de MP Checkout Pro, repetir el pago con el sandbox real; si no, dejarlo dicho en el PR.
- [ ] **Step 6:** `cd backend && pytest -q`; `cd frontend && npx vitest run && npm run build`; `cd menu-site && npx vitest run && npm run build`. Mergear `origin/main` en la rama y abrir el PR.
