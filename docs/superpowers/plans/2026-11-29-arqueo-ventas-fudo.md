# Ventas de Fudo (PedidosYa) en el arqueo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que cada venta de Fudo quede asignada a la caja abierta y el arqueo la sume según un mapeo configurable de medios de pago, con sincronización al cerrar.

**Architecture:** Columna `sales.cash_session_id` + tabla `sale_payments` (detalle de pagos de Fudo) + tabla de mapeo con historial. Un servicio nuevo `services/pos/fudo_cash.py` concentra asignación, totales por sesión y sync; `cash_service` lo consume en `expected_lines`, `session_summary`, `_take_unassigned` y `unassigned_payments`. Frontend: bloque "Ventas por Fudo" en caja/cierre/detalle y página de mapeo.

**Tech Stack:** Flask, SQLAlchemy, Alembic (Flask-Migrate), pytest; React + TanStack Query + Vitest.

**Spec:** `docs/superpowers/specs/2026-11-29-arqueo-ventas-fudo-design.md`

## Global Constraints

- Trabajar en el worktree `../galia-arqueo-fudo`, rama `feature/arqueo-ventas-fudo` (desde `origin/main` 7cc2828).
- Migración única `c0a0_fudo_sales_in_cash`, `down_revision = 'b9b0_cash_backdated_open'`; upgrade/downgrade/upgrade en Postgres de test antes del PR.
- Solo ventas `Sale.source == 'fudo'`; nunca `source='galia'`.
- Solo se asigna a sesiones `status='open'` e `is_practice=False`. Nunca a una cerrada.
- Para el arqueo manda la suma de `sale_payments.amount`, no `Sale.total`.
- Fechas: comparar todo en UTC naive (`opened_at`/`closed_at` se guardan así; `_datetime` del parseo devuelve aware).
- Medios sin mapeo = informativos. Nada de reglas de medios en el código: los valores iniciales los carga la migración solo si la tabla está vacía.
- Permiso nuevo `POSFudoMap` (módulo en tabla `modules`, sin permisos de rol: solo admin).
- Backend: correr con `FLASK_SKIP_DOTENV=1` y el venv `../galia-app/backend/venv`.

## Review Focus

1. Venta de Fudo cerrada a las 19:55 que se importa después de cerrar la caja de las 20:00 → queda sin caja, el arqueo cerrado no cambia (test en Task 2).
2. Venta "Mixto" con efectivo + Mercado pago → cada monto va a su medio (test en Task 4).
3. Venta reimportada con `update_existing=False` (camino "skipped", importada antes del deploy) → igual se asigna y carga pagos (test en Task 2).
4. Fudo caído o lento al abrir el cierre → el cierre funciona con aviso (test en Task 5).
5. Venta de Fudo cancelada después de asignarse a la caja abierta → sale del esperado (test en Task 2).

---

### Task 1: Migración y modelos

**Files:**
- Create: `backend/migrations/versions/c0a0_fudo_sales_in_cash.py`
- Create: `backend/app/models/fudo_cash.py` (`SalePayment`, `FudoPaymentMethodMap`, `FudoPaymentMethodMapEvent`)
- Modify: `backend/app/models/sale.py` (`cash_session_id`, relación `payments`), `backend/app/models/pos/cash.py` (`CashSession.fudo_synced_at`), `backend/app/models/__init__.py` (exportar)
- Test: `backend/tests/test_migration_chain.py`, `backend/tests/test_fudo_cash_models.py`

**Interfaces:**
- Produces: `Sale.cash_session_id: int|None`, `Sale.payments: list[SalePayment]` (cascade delete-orphan); `SalePayment(sale_id, method_name: str(100), amount: Numeric(12,2))`; `FudoPaymentMethodMap(fudo_name: str(100) unique, payment_method_id: int|None, updated_by: int|None, updated_at: datetime)`; `FudoPaymentMethodMapEvent(map_id, fudo_name, old_payment_method_id, new_payment_method_id, user_id, created_at)`; `CashSession.fudo_synced_at: datetime|None`; `OperationSettings`/config: `cash_registers` no cambia — el destino de Fudo es la columna nueva `CashRegister.receives_fudo: bool` (default false).

- [ ] **Step 1:** Tests: en `test_migration_chain.py` agregar `assert _revisions()['c0a0_fudo_sales_in_cash'] == ['b9b0_cash_backdated_open']`; en `test_fudo_cash_models.py`, `test_sale_payments_cascade` (borrar la venta borra sus pagos) y `test_map_fudo_name_unique` (IntegrityError al duplicar).
- [ ] **Step 2:** `pytest tests/test_migration_chain.py tests/test_fudo_cash_models.py -q` → FAIL.
- [ ] **Step 3:** Migración: columnas `sales.cash_session_id` (FK, index `idx_sales_cash_session`), `cash_sessions.fudo_synced_at`, `cash_registers.receives_fudo` (server_default false); tablas `sale_payments` (index en `sale_id`), `fudo_payment_method_maps`, `fudo_payment_method_map_events`; módulo `('POSFudoMap', 'Medios de Fudo', 'Mapeo de medios de pago de Fudo al arqueo', '/pos/config/fudo')` como en `b9a0_vouchers.py` pero sin `role_permissions`. Seed si la tabla está vacía, resolviendo `payment_method_id` por nombre exacto en `payment_methods` (si no existe → NULL): Efectivo Pedidos Ya→Efectivo, Efectivo→Efectivo, Mercado pago→MercadoPago, Getnetsantander→Débito, Online Pedidos Ya→NULL, Cuenta dni→NULL. Downgrade borra todo lo anterior (módulo incluido).
- [ ] **Step 4:** Modelos según Interfaces. Tests → PASS; además `pytest tests/test_migration_chain.py` con `test_single_head`.
- [ ] **Step 5:** Commit `feat(caja): migración y modelos de ventas de Fudo en el arqueo`.

### Task 2: Pagos de Fudo y asignación a la caja en la importación

**Files:**
- Modify: `backend/app/services/sale_fudo_parsing.py` (agregar `parse_fudo_payments`)
- Create: `backend/app/services/pos/fudo_cash.py`
- Modify: `backend/app/services/sales_sync_service.py` (`apply_fudo_sales`)
- Test: `backend/tests/test_fudo_cash_assign.py`

**Interfaces:**
- Consumes: modelos de Task 1.
- Produces:
  - `parse_fudo_payments(raw, index) -> list[dict(method_name: str, amount: Decimal)]` — pagos no cancelados; atributo de monto `amount` (verificar con `scripts/inspect_fudo_sales.py`; si viene vacío para todos, una fila con `medio_pago` y `total`).
  - `fudo_cash.to_utc_naive(dt) -> datetime|None`
  - `fudo_cash.target_session(cerrada_utc) -> CashSession|None` — sesión abierta, no práctica, `opened_at <= cerrada`; si hay varias, la de `register.receives_fudo`, si no la de menor `register.position`.
  - `fudo_cash.link_sale(sale, payments: list[dict]) -> None` — si la venta no está en una sesión cerrada: reescribe `sale.payments`; si `estado != 'Cerrada'` o suma de pagos == 0 → `cash_session_id = None`; si no tiene caja → `target_session`. Una venta con sesión cerrada no se toca.
  - `apply_fudo_sales` llama a `link_sale` en los tres caminos (nueva, `update_existing`, skipped); en skipped solo si la venta no tiene sesión cerrada.

- [ ] **Step 1:** Tests (helpers `make_register` de `cash_helpers`, payloads JSON:API armados a mano con `included` de payments y paymentMethod):
  - `test_new_fudo_sale_assigned_to_open_session` → `sale.cash_session_id == session.id`, `len(sale.payments) == 1`
  - `test_sale_closed_before_opening_stays_unassigned`
  - `test_late_sale_after_close_stays_unassigned` (sesión cerrada 20:00, venta cerrada 19:55) → `None`
  - `test_skipped_existing_sale_gets_linked` (venta pre-existente sin pagos, `update_existing=False`) → asignada y con pagos
  - `test_cancelled_in_fudo_removed_from_open_session` → `None` y `estado == 'Cancelada'`
  - `test_sale_in_closed_session_untouched` con `update_existing=True` → mismo `cash_session_id` y pagos
  - `test_zero_payments_not_assigned`, `test_practice_session_ignored`, `test_galia_source_ignored`
  - `test_mixed_payments_parsed` → dos filas con sus montos
- [ ] **Step 2:** `pytest tests/test_fudo_cash_assign.py -q` → FAIL.
- [ ] **Step 3:** Implementar según Interfaces. Para que `update_existing` traiga cancelaciones, `apply_fudo_sales` ya actualiza `estado` desde `parse_fudo_sale`.
- [ ] **Step 4:** Tests → PASS; correr también `tests/test_sales_sync*.py` y `tests/test_fudo*` existentes → sin regresiones.
- [ ] **Step 5:** Commit `feat(caja): asignar ventas de Fudo a la caja abierta al importarlas`.

### Task 3: Apertura con hora anterior y ventas de Fudo sin caja

**Files:**
- Modify: `backend/app/services/pos/cash_service.py` (`_take_unassigned`, `unassigned_payments`)
- Modify: `backend/app/services/pos/fudo_cash.py` (`take_unassigned_fudo`, `unassigned_fudo_sales`)
- Test: `backend/tests/test_fudo_cash_backdated.py`

**Interfaces:**
- Produces: `fudo_cash.take_unassigned_fudo(session, since) -> dict(fudo_taken: int, fudo_total: Decimal)` (ventas `source='fudo'`, `estado='Cerrada'`, sin caja, `cerrada >= since`, suma de pagos > 0); `_take_unassigned` agrega esas claves a su resultado (llega al evento de apertura). `fudo_cash.unassigned_fudo_sales(start, end) -> list[dict(id, external_id, cerrada, method_name, amount, tipo_venta)]`; `unassigned_payments` devuelve además las de Fudo con `source: 'fudo'` (las del POS con `source: 'galia'`), ordenadas por hora.

- [ ] **Step 1:** Tests `test_backdated_open_takes_fudo_sales` (venta Fudo sin caja 14:05, apertura 14:00 → asignada, evento con `fudo_taken == 1`), `test_backdated_open_skips_fudo_before_since`, `test_unassigned_lists_fudo_sales` (API `GET /api/v1/pos/cash/unassigned-payments` incluye la venta con `source == 'fudo'`).
- [ ] **Step 2:** FAIL. **Step 3:** implementar. **Step 4:** PASS + `tests/test_pos_cash_backdated.py` sigue en verde.
- [ ] **Step 5:** Commit `feat(caja): la apertura con hora anterior toma las ventas de Fudo sin caja`.

### Task 4: Cálculo del arqueo con Fudo

**Files:**
- Modify: `backend/app/services/pos/fudo_cash.py` (`session_fudo_lines`), `backend/app/services/pos/cash_service.py` (`expected_lines`, `session_summary`)
- Test: `backend/tests/test_fudo_cash_summary.py`

**Interfaces:**
- Produces: `fudo_cash.session_fudo_lines(session_id) -> list[FudoLine]`, `FudoLine = namedtuple('FudoLine', 'method_name count amount payment_method_id')` (agrupado por `SalePayment.method_name`, `payment_method_id` del mapeo o None). `Line` de `cash_service` gana el campo `fudo` (Decimal). `expected_lines` suma `fudo` a `expected` del medio mapeado; `session_summary` usa `cash.fudo` en `expected_cash` y agrega `cash.fudo`, `fudo: [{method_name, count, amount, payment_method_id, payment_method_name}]`, `fudo_total`, `turn_total` (= `collected_net` + `fudo_total`), `fudo_synced_at` (iso o null), `fudo_unmapped: [str]`. El cierre (`CashSessionCount.expected`) toma `line.expected` → ya incluye Fudo, sin cambios en `close_session`.

- [ ] **Step 1:** Tests:
  - `test_fudo_cash_mapped_adds_to_expected_cash`: fondo 7000 + venta POS efectivo 2800 + Fudo "Efectivo Pedidos Ya" 12500 → `summary['cash']['expected'] == 22300.0` y la línea de efectivo de `expected_lines` igual
  - `test_fudo_online_is_informative`: "Online Pedidos Ya" 61200 → no cambia ningún `expected`; aparece en `summary['fudo']` con `payment_method_id is None`; `turn_total` la incluye
  - `test_fudo_mixed_split_by_method`: Mixto 3000 efectivo + 2000 "Mercado pago" → efectivo +3000, MercadoPago +2000
  - `test_unmapped_method_listed`: "Rappi" → en `fudo_unmapped`
  - `test_close_counts_include_fudo`: cerrar contando el esperado → diferencia 0 en efectivo
- [ ] **Step 2:** FAIL. **Step 3:** implementar con una sola consulta en `session_fudo_lines` reusada por ambos. **Step 4:** PASS + `tests/test_pos_cash_*.py` en verde.
- [ ] **Step 5:** Commit `feat(caja): el arqueo suma las ventas de Fudo según el mapeo de medios`.

### Task 5: Sincronización de Fudo desde la caja

**Files:**
- Modify: `backend/app/services/pos/fudo_cash.py` (`sync_session`), `backend/app/routes/pos_cash.py`, `backend/app/utils/fudo_client.py` (parámetro `timeout` opcional si hace falta)
- Test: `backend/tests/test_fudo_cash_sync.py`

**Interfaces:**
- Produces: `fudo_cash.sync_session(session, client_factory=FudoClient, timeout=15) -> dict(ok: bool, imported: int, updated: int, synced_at: str|None, error: str|None)`. Solo sesiones abiertas (si no, `PosError` 400 'La caja no está abierta'). Con `cutover.fudo_off()` → `ok=False, error='Fudo está apagado'`. Pide `get_all_sales_with_included(start=opened_at−12h, end=ahora, states=('CLOSED','CANCELED'))`, aplica con `apply_fudo_sales(payload, update_existing=True)` (Task 2 protege las sesiones cerradas), commit, `session.fudo_synced_at = now()`. Cualquier excepción del cliente → rollback, `ok=False, error='No se pudieron traer las ventas de Fudo'`, sin lanzar.
- Ruta: `POST /api/v1/pos/cash/sessions/<id>/fudo-sync`, `@module_required('POS')`, 200 con el dict (también cuando `ok=False`).

- [ ] **Step 1:** Tests con un `client_factory` falso: `test_sync_imports_and_assigns`, `test_sync_fudo_off_returns_warning`, `test_sync_client_error_does_not_raise` (y `fudo_synced_at` no cambia), `test_sync_closed_session_rejected`, `test_sync_endpoint_cashier_allowed` (usuario con módulo `POS`, no admin → 200).
- [ ] **Step 2:** FAIL. **Step 3:** implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(caja): traer de Fudo las ventas del turno desde la caja`.

### Task 6: API del mapeo de medios de Fudo

**Files:**
- Create: `backend/app/routes/fudo_payment_maps.py` (blueprint registrado en `app/__init__.py`)
- Modify: `backend/app/services/pos/fudo_cash.py` (`list_maps`, `set_map`)
- Test: `backend/tests/test_fudo_payment_maps_api.py`

**Interfaces:**
- Produces:
  - `GET /api/v1/pos/fudo-payment-maps` (`POSFudoMap`) → `{maps: [{fudo_name, payment_method_id, payment_method_name, updated_at, seen: bool}], payment_methods: [{id, name}], registers: [{id, name, receives_fudo}]}` — incluye también los `medio_pago` distintos de ventas `source='fudo'` sin fila (con `payment_method_id: null`, `seen: true`).
  - `PUT /api/v1/pos/fudo-payment-maps` body `{fudo_name, payment_method_id|null}` → crea/actualiza y registra `FudoPaymentMethodMapEvent` solo si cambió.
  - `PUT /api/v1/pos/fudo-payment-maps/register` body `{register_id}` → deja `receives_fudo=True` solo en esa caja (evento en el historial con `fudo_name='__register__'`).
  - `GET /api/v1/pos/fudo-payment-maps/history` → últimos 100 eventos con usuario.
- [ ] **Step 1:** Tests: `test_cashier_without_module_forbidden` (solo `POS` → 403), `test_admin_sets_map_and_history`, `test_unchanged_value_no_event`, `test_seen_unmapped_names_listed`, `test_set_receiving_register`.
- [ ] **Step 2:** FAIL. **Step 3:** implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(caja): configuración de medios de pago de Fudo con historial`.

### Task 7: Frontend

**Files:**
- Create: `frontend/src/pos/cash/FudoSalesBlock.jsx`, `frontend/src/pos/config/FudoPaymentMapsPage.jsx`
- Modify: `frontend/src/pos/api/posApi.js` (`posCashApi.fudoSync(id)`, `fudoMapsApi.{list,set,setRegister,history}`), `frontend/src/pos/hooks/keys.js`, `frontend/src/pos/cash/CashSummaryCards.jsx` (línea "Fudo" en efectivo cuando `cash.fudo > 0`), `frontend/src/pos/cash/CashPage.jsx` (bloque + botón "Actualizar Fudo"), `frontend/src/pos/cash/CloseSessionModal.jsx` (al montar llama `fudoSync`, muestra "Trayendo ventas de Fudo…", luego refetch del resumen y "Fudo actualizado a las hh:mm" o el aviso de error; el botón de confirmar se habilita igual si falla), `frontend/src/pages/CashSessionDetail.jsx` (bloque sin botón), `frontend/src/pages/CashSessions.jsx` (pagos sin caja con origen Fudo), `frontend/src/pos/config/PosConfigPage.jsx` (link a `/pos/config/fudo` si `hasModuleAccess('POSFudoMap')`), router (`/pos/config/fudo`, `RoleProtectedRoute moduleName="POSFudoMap"`)
- Test: `frontend/src/pos/utils/fudoSummary.test.js` (+ `frontend/src/pos/utils/fudoSummary.js`)

**Interfaces:**
- Consumes: `summary.fudo`, `fudo_total`, `turn_total`, `fudo_synced_at`, `fudo_unmapped`, `cash.fudo` (Task 4); endpoints de Tasks 5 y 6.
- Produces: `fudoSummary.syncLabel(syncedAt: string|null, now: Date) -> string` ('Fudo sin actualizar' | 'Fudo actualizado a las HH:MM' en hora Argentina); `fudoSummary.destinationLabel(line) -> string` (`payment_method_name` o 'informativo').
- Textos fijos del spec: "Ventas por Fudo", "Actualizar Fudo", "Trayendo ventas de Fudo…", "No se pudieron traer las ventas de Fudo (última actualización hh:mm)", "Fudo está apagado", "Hay medios de Fudo sin configurar: …", "Total vendido en el turno", "Solo informativo".

- [ ] **Step 1:** Tests Vitest de `syncLabel` (null, una hora UTC que en Argentina es otro día) y `destinationLabel`.
- [ ] **Step 2:** FAIL. **Step 3:** implementar util y componentes. **Step 4:** `npx vitest run` → PASS; `npm run build` sin errores.
- [ ] **Step 5:** Commit `feat(caja): ventas de Fudo en la caja, el cierre y el detalle del arqueo`.

### Task 8: Verificación de punta a punta

- [ ] **Step 1:** Postgres descartable en el scratchpad: backup de `sales` (`pg_dump -t sales`), conteos de `sales` antes; `flask db upgrade`, `downgrade`, `upgrade`; conteos iguales después.
- [ ] **Step 2:** Levantar backend + frontend locales (configuraciones `arqueo-fudo-backend`/`arqueo-fudo-frontend` en `.claude/launch.json`, con `FUDO_API_KEY` vacío). Cargar ventas de Fudo de prueba con `apply_fudo_sales` desde un payload armado (efectivo PedidosYa, online, mixto). Abrir caja, ver el bloque y el esperado, configurar un medio desde la página de mapeo, cerrar (con Fudo sin credenciales debe mostrar el aviso y cerrar igual), ver el detalle del arqueo cerrado.
- [ ] **Step 3:** Suite completa del backend relacionada (`pytest tests/test_pos_cash_* tests/test_fudo_* tests/test_sales_sync* tests/test_migration_chain.py -q`) y `npx vitest run`.
- [ ] **Step 4:** `git fetch && git merge origin/main`, reencadenar la migración si entró otra; abrir PR.
