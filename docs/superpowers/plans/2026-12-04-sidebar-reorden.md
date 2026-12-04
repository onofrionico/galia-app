# Reordenamiento del sidebar — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reordenar el menú lateral por tareas (grupos coherentes ordenados por frecuencia + Configuración al final), con nombres claros y títulos de página alineados.

**Architecture:** La definición del menú sale de `Sidebar.jsx` a un módulo puro `navConfig.js` (datos + funciones de filtrado y de ruta activa), testeado con vitest. `Sidebar.jsx` solo renderiza. Los títulos `<h1>` de las páginas renombradas se ajustan a mano. Sin cambios de rutas, permisos ni backend.

**Tech Stack:** React 18, react-router-dom (`NavLink`), Tailwind con tokens Galia, lucide-react 0.303, vitest 1.6.

**Spec:** `docs/superpowers/specs/2026-12-04-sidebar-reorden-design.md`

## Global Constraints

- Worktree: `C:\Users\onofr\Desktop\galia-sidebar`, rama `feature/sidebar-reorden` (sale de `origin/main`). Correr `npm install` en `frontend/` del worktree antes del primer test.
- Rutas, permisos y backend sin cambios: cada entrada conserva exactamente su `module` / `anyModule` / `adminOnly` actual.
- Coral y lima no van como color de texto: el acento del grupo solo en ícono y borde izquierdo; texto en crema.
- Ningún ícono se repite entre entradas (los íconos de grupo pueden coincidir con alguno de entrada).
- Textos en español rioplatense, exactamente como en la tabla de la Task 1.

## Review Focus

1. Ruta con prefijo compartido (`/products/modifiers`, `/products/42`, `/menu/inbox`, `/payroll/7`, `/cash-sessions/3`) → se marca y abre el grupo de la entrada más específica, no otra.
2. Rutas fuera de grupos (`/dashboard`, `/profile`, `/my-schedule`) → `getActiveGroup` devuelve `null` y queda abierto el grupo recordado.
3. Primera vez sin grupo recordado → abre "Ventas y caja" solo si la persona lo ve; si no (empleada), ninguno.
4. Grupo Configuración para un no-admin con módulo Schedules → ve solo Horario del local, Vacaciones del local y Feriados.
5. `/payroll-claims` no debe matchear `/payroll` por `startsWith` (prefijo sin `/`).

---

### Task 1: `navConfig.js` — datos y funciones puras

**Files:**
- Create: `frontend/src/components/layout/navConfig.js`
- Test: `frontend/src/components/layout/navConfig.test.js`

**Interfaces:**
- Produces:
  - `homeItem`, `profileItem`: `{ to, icon, label }`
  - `employeeItems: Item[]` (entradas personales, sin Inicio ni perfil)
  - `DEFAULT_GROUP = 'ventas'`
  - `navGroups: Group[]` donde `Group = { id, label, icon, accentText, accentBorder, items: Item[] }` y `Item = { to, icon, label, module?, anyModule?, adminOnly?, subItem?, end? }`
  - `filterItems(items: Item[], canSee: (Item) => boolean): Item[]`
  - `filterGroups(groups: Group[], canSee): Group[]` — filtra ítems y descarta grupos vacíos
  - `matchesPath(pathname: string, to: string): boolean` — `pathname === to || pathname.startsWith(to + '/')`
  - `getActiveGroup(pathname: string, groups?: Group[] = navGroups): string | null` — busca, entre todos los ítems de `groups`, la entrada con `to` más largo para la que `matchesPath` da `true`; devuelve el `id` de su grupo o `null`.
  - `getInitialGroup(pathname: string, stored: string | null, visible: Group[]): string | null` — `getActiveGroup(pathname, visible)` si no es null; si no, `stored` si está entre los `visible`; si no, `DEFAULT_GROUP` si está entre los `visible`; si no, `null`.

Contenido exacto (label → ruta · permiso · ícono lucide):

| Bloque | Label | Ruta | Permiso | Ícono |
|---|---|---|---|---|
| home | Inicio | /dashboard | — | LayoutDashboard |
| employee | Mi grilla | /my-schedule | module MySchedule | Calendar |
| employee | Fichar | /time-tracking | module MySchedule | LogIn |
| employee | Mis ausencias | /my-absence-requests | module MySchedule | CalendarX |
| employee | Mis sueldos | /my-payrolls | module MyPayroll | Wallet |
| employee | Mis documentos | /my-documents | module MyPayroll | FolderOpen |
| `ventas` "Ventas y caja" (ShoppingBag, lime) | Abrir POS | /pos | anyModule [POS, Camarero] | Store |
| ventas | Camarero | /camarero | anyModule [POS, Camarero] | Smartphone |
| ventas | Ventas | /sales | module Sales | ShoppingCart |
| ventas | Cajas y arqueos | /cash-sessions | module POS | Banknote |
| ventas | Comprobantes | /fiscal/invoices | module POS | FileText |
| ventas | Conciliación Mercado Pago | /mp/reconciliation | module Conciliar | Scale |
| `gastos` "Gastos y proveedores" (Landmark, rose-200) | Gastos | /expenses | module Expenses | Receipt |
| gastos | Proveedores | /suppliers | module Suppliers | Truck |
| `equipo` "Equipo" (UsersRound, coral) | Grilla de horarios | /schedules | module Schedules | CalendarDays |
| equipo | Fichajes | /admin-time-tracking | module Schedules | Clock |
| equipo | Importar fichajes (sub) | /import-time-tracking | module Schedules | Upload |
| equipo | Solicitudes de ausencia | /absence-requests | adminOnly | CalendarClock |
| equipo | Empleados | /employees | module Employees | Users |
| equipo | Sueldos | /payroll | module Payroll | Coins |
| equipo | Reclamos de sueldos (sub) | /payroll-claims | module Payroll | AlertTriangle |
| `cocina` "Cocina y productos" (CookingPot, amber-200) | Productos (`end: true`) | /products | module Products | UtensilsCrossed |
| cocina | Modificadores (sub) | /products/modifiers | module Products | SlidersHorizontal |
| cocina | Categorías (sub) | /product-categories | module Products | Tags |
| cocina | Recetas | /recipes | module Recipes | ChefHat |
| cocina | Insumos | /supplies | module Stock | Wheat |
| cocina | Stock | /stock | module Stock | Boxes |
| `clientes` "Clientes y promociones" (HeartHandshake, blue-200) | Carta digital (`end: true`) | /menu | module Menu | BookOpen |
| clientes | Novedades de la carta (sub) | /menu/inbox | module Menu | Inbox |
| clientes | Cafecitos | /fidelizacion | module Fidelizacion | Coffee |
| clientes | Vouchers | /vouchers | module Vouchers | Ticket |
| clientes | Eventos | /cena-magnolia | module Eventos | PartyPopper |
| `reportes` "Reportes" (LineChart, cream) | Reportes | /reports | module Reports | BarChart3 |
| reportes | Pronósticos | /ml-dashboard | module Reports | TrendingUp |
| `config` "Configuración" (Settings, gray-300) | Permisos | /permissions | adminOnly | Shield |
| config | Marca | /admin/branding | adminOnly | Image |
| config | Horario del local | /store-hours | module Schedules | Clock4 |
| config | Vacaciones del local | /vacation-periods | module Schedules | Palmtree |
| config | Feriados | /holidays | module Schedules | Flag |
| config | Puestos y tarifas | /job-positions | module Employees | Briefcase |
| config | Categorías de gastos | /expense-categories | module Expenses | Tag |
| config | POS e impresión | /admin/pos-settings | adminOnly | Printer |
| config | Facturación ARCA | /admin/fiscal | adminOnly | FileCheck |
| config | Mercado Pago | /admin/mercadopago | adminOnly | CreditCard |
| config | Corte con Fudo | /admin/fudo-cutover | adminOnly | Power |
| profile | Mi perfil | /profile | — | User |

Orden de grupos: ventas, gastos, equipo, cocina, clientes, reportes, config.
Acentos (clases Tailwind): ventas `text-galia-lime`/`border-galia-lime`, gastos `text-rose-200`/`border-rose-200`, equipo `text-galia-coral`/`border-galia-coral`, cocina `text-amber-200`/`border-amber-200`, clientes `text-blue-200`/`border-blue-200`, reportes `text-galia-cream`/`border-galia-cream`, config `text-gray-300`/`border-gray-300`.

- [ ] **Step 1: Escribir los tests que fallan** en `navConfig.test.js`:
  - `getActiveGroup('/products/modifiers')` → `'cocina'`; `'/products/42'` → `'cocina'`; `'/menu/inbox'` → `'clientes'`; `'/cash-sessions/3'` → `'ventas'`; `'/sales'` → `'ventas'`; `'/expenses'` → `'gastos'`; `'/schedules'` → `'equipo'`; `'/payroll/7'` → `'equipo'`; `'/payroll-claims'` → `'equipo'`.
  - `getActiveGroup('/dashboard')`, `'/profile'`, `'/my-schedule'` → `null`.
  - `getInitialGroup('/dashboard', null, navGroups)` → `'ventas'`; `getInitialGroup('/dashboard', 'cocina', navGroups)` → `'cocina'`; `getInitialGroup('/stock', 'equipo', navGroups)` → `'cocina'`; `getInitialGroup('/dashboard', 'ventas', [])` → `null`.
  - `matchesPath('/payroll-claims', '/payroll')` → `false`; `matchesPath('/payroll/7', '/payroll')` → `true`.
  - `filterGroups(navGroups, i => i.module === 'Schedules')` → ids `['equipo','config']`; en `config` labels `['Horario del local','Vacaciones del local','Feriados']`; en `equipo` labels `['Fichajes','Importar fichajes']`.
  - `filterGroups(navGroups, () => false)` → `[]`.
  - Orden: `navGroups.map(g => g.id)` → `['ventas','gastos','equipo','cocina','clientes','reportes','config']`.
  - Unicidad: el conjunto de íconos de `[homeItem, profileItem, ...employeeItems, ...navGroups.flatMap(g => g.items)]` no tiene repetidos; el conjunto de `to` tampoco.
  - Ningún `label` de grupo es igual al `label` de una de sus entradas, salvo `reportes` (assert explícito de la excepción).
- [ ] **Step 2: Correr** `npx vitest run src/components/layout/navConfig.test.js` → FAIL (módulo inexistente).
- [ ] **Step 3: Implementar `navConfig.js`** con la tabla de arriba y las funciones de Interfaces.
- [ ] **Step 4: Correr** el mismo comando → PASS.
- [ ] **Step 5: Commit** `feat(sidebar): definición del menú por tareas en navConfig`

> Nota: el grupo "Reportes" con entrada "Reportes" es la única repetición aceptada (grupo de dos entradas donde la principal es el reporte general). Si en la revisión se prefiere, la entrada puede llamarse "Ventas y costos"; no está en el spec, así que queda como está.

### Task 2: `Sidebar.jsx` renderiza desde `navConfig`

**Files:**
- Modify: `frontend/src/components/layout/Sidebar.jsx` (reemplaza `alwaysVisibleAdmin`, `alwaysVisibleEmployee`, `navGroups`, `getActiveGroup` locales)

**Interfaces:**
- Consumes: todo lo que produce la Task 1.

- [ ] **Step 1: Orden de render**
  1. Logo (sin cambios).
  2. `homeItem`.
  3. Si `!isAdmin()`: `filterItems(employeeItems, canSee)`.
  4. Grupos: `filterGroups(navGroups, canSee)` con el acordeón actual (mismo `localStorage` `sidebar_open_group`). Estado inicial con `getInitialGroup(location.pathname, localStorage.getItem('sidebar_open_group'), visibleGroups)`; el `useEffect` por ruta sigue usando `getActiveGroup`.
  5. `profileItem` al final, separado por `border-t border-white/10 mt-2 pt-2`.
- [ ] **Step 2: Acento solo en ícono y borde.** En el botón del grupo activo, cambiar `${group.accentText} bg-white/5` por `text-galia-cream bg-white/5`; el `GroupIcon` conserva `group.accentText`; el borde conserva `group.accentBorder`.
- [ ] **Step 3: Verificación local.** `npm run build` en `frontend/` sin errores; `npx vitest run` → todo verde.
- [ ] **Step 4: Commit** `feat(sidebar): grupos por tarea ordenados por uso y perfil al final`

### Task 3: Títulos de página alineados con el menú

**Files (solo el texto del `<h1>`):**
- `pages/Dashboard.jsx:348` "Dashboard" → "Inicio"; `:215` "Mi Dashboard" → "Inicio"
- `pages/AdminTimeTracking.jsx:200` "Gestión de Horas Trabajadas" → "Fichajes"
- `pages/ImportTimeTracking.jsx:85` "Importar Registros de Horas" → "Importar fichajes"
- `pages/PayrollClaims.jsx:106` "Reclamos de Nóminas" → "Reclamos de sueldos"
- `pages/MLDashboard.jsx:96` "Dashboard ML" → "Pronósticos"
- `pages/MenuInbox.jsx:80` "Nuevos y alertas" → "Novedades de la carta"
- `pages/Menu.jsx:118` "Carta" → "Carta digital"
- `pages/Loyalty.jsx:24` "Fidelización" → "Cafecitos"
- `pages/CenaMagnolia.jsx:48` "Cena Magnolia" → "Eventos"
- `pages/StoreHours.jsx:116` "Horarios de Local" → "Horario del local"
- `pages/VacationPeriods.jsx:135` "Períodos de Vacaciones" → "Vacaciones del local"
- `pages/JobPositions.jsx:168` "Puestos de Trabajo" → "Puestos y tarifas"
- `pages/CashSessions.jsx:85` "Cajas" → "Cajas y arqueos"
- `pages/admin/BrandingConfig.jsx:80` "Configuración de Branding" → "Marca"
- `pages/admin/PosSettings.jsx:88` "Ajustes del POS" → "POS e impresión"
- `pages/admin/FiscalSettings.jsx:71` "Facturación" → "Facturación ARCA"
- `pages/admin/MercadoPagoSettings.jsx:56` "MercadoPago" → "Mercado Pago"
- `pages/MySchedule.jsx:100` "Mi Horario" → "Mi grilla"
- `pages/TimeTracking.jsx:142` "Carga de Horarios" → "Fichar"
- `pages/MyPayrolls.jsx:107` "Mis Nóminas" → "Mis sueldos"
- `pages/MyDocuments.jsx:113` "Mis Recibos" → "Mis documentos"

- [ ] **Step 1: Cambiar los textos** (si algún test o `getByText` del repo usa el texto viejo, actualizarlo: `grep -rn "<texto viejo>" frontend/src`).
- [ ] **Step 2:** `npm run build` y `npx vitest run` → verde.
- [ ] **Step 3: Commit** `chore(ui): títulos de página iguales al menú`

### Task 4: Prueba real y PR

- [ ] **Step 1:** Levantar backend y frontend locales del worktree; entrar como admin y recorrer: cada entrada abre su página, el grupo correcto queda marcado en `/products/modifiers`, `/menu/inbox`, `/payroll/<id>`, `/cash-sessions/<id>`; con `localStorage` limpio, en `/dashboard` arranca abierto "Ventas y caja". Captura del sidebar con un grupo abierto.
- [ ] **Step 2:** Entrar con un usuario empleada (sin módulos de gestión): ve Inicio, Mi grilla, Fichar, Mis ausencias, Mis sueldos, Mis documentos, Mi perfil, sin grupos. Si no hay usuario de prueba local, decirlo.
- [ ] **Step 3:** Vista celular (375px): abre y cierra el menú, "Ventas y caja" abierto entra sin scroll horizontal.
- [ ] **Step 4:** `git fetch && git merge origin/main`, correr tests, push y abrir PR contra `main` con captura y lista de renombres.
