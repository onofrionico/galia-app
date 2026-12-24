# Galia App: contexto para Claude

Sistema de gestión de **Galia**, cafetería con servicio a la mesa. Lo usan el dueño o admin, los empleados, los mozos (camarero) y la caja (POS). También tiene sitios públicos: la carta digital, Mis cafecitos (fidelización), la Cena Magnolia (reservas) y /links.

Este archivo es la **memoria compartida entre sesiones**. Cada sesión de Claude arranca de cero desde `main` y solo sabe lo que está en el repo. Si una decisión no quedó acá, en `docs/` o en el código mergeado, la próxima sesión no la conoce.

## Idioma y estilo

- La UI, los textos, los commits, los títulos de PR y la documentación van en **español rioplatense** ("elegí", "cobrá").
- Los montos se muestran en formato argentino (`1.234,56`): `frontend/src/utils/moneyFormat.js`, `MoneyFormat.jsx`, `MoneyInput.jsx`; en el backend, `app/utils/format_utils.py`.
- La zona horaria del negocio es Argentina (`America/Argentina/Buenos_Aires`). Usá `app/utils/timezone_utils.py`.

## Stack y estructura

| Parte | Dónde | Tecnología |
|---|---|---|
| API | `backend/app` (`routes/`, `services/`, `models/`, `tasks/`) | Flask, SQLAlchemy, Alembic (`flask db`), PostgreSQL |
| Admin + empleados | `frontend/src/pages`, `components` | React 18, Vite, Tailwind, React Query |
| POS (caja) | `frontend/src/pos` | Impresión con QZ Tray |
| Camarero (mozos) | `frontend/src/camarero` | |
| Sitios públicos | `menu-site/src` (carta, `cafecitos/`, `magnolia/`, links) | Vite + React |
| Worker de la carta | `backend/app/tasks/menu_tasks.py` | |

Deploy en **Render** (`render.yaml`): `galia-backend`, `galia-frontend`, `galia-carta`, `galia-menu-sync` y la base `galia-db`. Cada PR genera un Preview Environment (ver `PREVIEW_ENVIRONMENTS.md`).

Integraciones: **Fudo** (sincronización de ventas, gastos, productos y caja), **ARCA/AFIP WSFE** (facturación electrónica, `services/fiscal`, `docs/pos/facturacion-arca.md`), **Mercado Pago** (`services/mercadopago`), S3 (documentos), mail.

## Comandos

```bash
# Backend
cd backend && python -m pytest -q          # los tests *_pg necesitan POS_PG_TEST_URL (Postgres)
cd backend && flask db upgrade              # migraciones
# Frontend
cd frontend && npm test && npm run build
cd frontend && npm run lint
```

El CI (`.github/workflows/ci.yml`) exige:
- **Un solo head de migraciones.** Además corre upgrade, downgrade y upgrade.
- Los tests del backend.
- Los tests y el build del frontend.

## Cómo trabajamos (sesiones en paralelo)

Hay muchas sesiones abiertas a la vez, cada una con un cambio chico o un feature. Para que el contexto se comparta:

1. **Una sesión = una rama = un PR.** Arrancá siempre desde `main` actualizado. Al terminar, abrí el PR. Si un trabajo queda en una rama sin PR, las demás sesiones no lo ven y se pierde.
2. **Antes de empezar, mirá los PRs abiertos** (`gh api "repos/onofrionico/galia-app/pulls?state=open"`). Puede haber otra sesión tocando los mismos archivos.
3. **Migraciones:** si otra sesión mergeó una migración antes que vos, rebasá o mergeá `main` y re-encadená `down_revision` para que haya un solo head.
4. **Specs y planes:** todo requisito funcional nuevo se documenta en `docs/superpowers/specs/AAAA-MM-DD-<tema>-design.md`. El plan de implementación va en `docs/superpowers/plans/AAAA-MM-DD-<tema>.md`. Si cambian los requisitos de algo existente, actualizá su spec.
5. **Decisiones que valen para todo el proyecto** (convenciones, "esto no se hace así porque…", gotchas de integraciones) van en la sección de abajo de este archivo, en el mismo PR del cambio.
6. Las guías operativas para el equipo van en `docs/pos/` y `docs/`.

## Decisiones y gotchas

Agregar acá lo que la próxima sesión necesita saber y no es obvio leyendo el código.

- El backend valida los permisos con `@admin_required` y el sistema de permisos (`routes/permissions.py`). Ocultarlo en el frontend no alcanza.
- ARCA es la fuente de verdad de lo facturado. Puede haber varias razones sociales, cada una con su tope por recategorización.
- En el POS, los productos iguales se agrupan en la tanda, la precuenta, el ticket y la factura.
- Los tests no salen a servicios externos (Fudo, AWS, ARCA, Anthropic, Gemini). Para eso están los fakes y helpers de `backend/tests/*_fakes.py` y `*_helpers.py`.
- Mientras no haya costo por producto cargado, el **% de costo de mercadería** se estima como gastos directos sobre ventas cerradas de los últimos 3 meses completos (`services/vouchers/economics.cost_rate`). Usalo en vez de inventar otro promedio.
- **PedidosYa** entra al POS por la POS Integration Middleware (flujo indirecto, `routes/pedidosya.py`). Todo lo que depende del formato del pedido está en `services/pedidosya/parsing.py`; hasta validarlo en el staging de PedidosYa, sus nombres de campos no son oficiales. Spec: `docs/superpowers/specs/2026-12-14-pedidosya-pos-design.md`.
- **Cena Magnolia:** las reservas pueden ser `source='manual'` (cargadas desde Galia): pueden **no tener mail ni teléfono** (solo el nombre es obligatorio) y pueden tener **seña $0**. Todo lo que mande mails o aplique la seña tiene que contemplarlo. Spec: `docs/superpowers/specs/2026-12-15-magnolia-reservas-manuales-design.md`.
- **Monitor de cocina:** las `print_stations` son las estaciones de preparación. Cada una elige impresora (`prints_orders`), pantalla (`screen_enabled`, en `/cocina`) o las dos. Las comandas de pantalla (`kitchen_tickets`) se crean en `confirm_pending`, igual que las impresas. El estado sale de las horas de cada ítem (`prep_started_at`, `prep_ready_at`, `delivered_at`): no lo guardes aparte. La cocina marca *lista* y el mozo o la caja marcan *entregada*. Spec: `docs/superpowers/specs/2026-12-17-monitor-cocina-design.md`.
- **Gift cards** (`services/gift_cards/`) son un **medio de pago**, no un descuento: la plata entró al venderla. El saldo es la suma del libro `gift_card_movements` (carga, consumo, consumo anulado); el estado se deriva. El medio `PaymentMethod.is_gift_card` no va a ninguna caja ni al cierre, y se cobra solo por `POST /gift-cards/pos-sales/<id>/pay` (el `add_payment` genérico lo rechaza). La venta de la tarjeta entra como ingreso (`deposit`) de la caja abierta con su medio de pago, y los ingresos que no son efectivo suman al esperado de su medio en el cierre. Se **factura al venderla** (factura sin venta, `invoices.gift_card_id`, `services/gift_cards/invoicing.py`) si se cobró con un medio que factura Galia; el consumo con el medio Gift card no se factura nunca (`fiscal.settings.external_method_ids`). Spec: `docs/superpowers/specs/2026-12-18-gift-cards-design.md`.
- **Cambiar el medio de pago** de una venta cerrada del POS es `POST /pos/payments/<id>/method`: anula el pago y crea otro igual con el medio nuevo, sin reabrir la venta, en la caja abierta. La fila de `sales` se actualiza con `projection.refresh_payment_method`. Spec: `docs/superpowers/specs/2026-12-24-cambiar-medio-de-pago-pos-design.md`.
- **Caja del evento:** las ventas de una cena (mismo día comercial según `event_cash.sale_day`: apertura con corte a las 6, no `PosSale.business_date`, que es día calendario; con seña aplicada o con el producto de la cena `dinner_events.product_id`) quedan marcadas en `sales.dinner_event_id` y los reportes mensuales las excluyen. Toda consulta nueva de reportes sobre `Sale` tiene que filtrar `Sale.dinner_event_id.is_(None)`. Spec: `docs/superpowers/specs/2026-12-18-caja-del-evento-design.md`.
- **Página /nosotros (Google y asistentes de IA):** los datos del local (dirección, teléfono, horarios, feriados) están en `menu-site/src/seo/business.js` y tienen que coincidir con la ficha de Google Maps. La lista de productos de `/nosotros` y `llms.txt` se arma en el build de `galia-carta`, sin precios. Spec: `docs/superpowers/specs/2026-12-22-pagina-nosotros-asistentes-design.md`.
- **Premios por horario:** un premio de cafecitos puede canjearse solo ciertos días, en una franja y entre dos fechas (`services/loyalty/schedule.py`, hora de Argentina y día del calendario, no el comercial). La franja excluye el fin y el período incluye las dos fechas. Fuera de la ventana el premio no se canjea (no es otro precio). Toda lista nueva de premios para la caja o la carta tiene que usar `schedule.visible_rewards` e `is_available`. Spec: `docs/superpowers/specs/2026-12-23-premios-por-horario-design.md`.
