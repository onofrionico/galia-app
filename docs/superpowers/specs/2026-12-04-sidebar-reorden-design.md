# Reordenamiento del sidebar — diseño corto

Fecha: 2026-12-04 · Rama: `feature/sidebar-reorden`

## Por qué

El sidebar creció módulo a módulo: "Finanzas" tiene 14 entradas que mezclan operación diaria,
promociones, contabilidad y sueldos; hay grupos con una entrada del mismo nombre ("Carta › Carta"),
nombres poco claros ("Dashboard ML", "Gestión de Horas", "Mis Recibos") y páginas sin entrada.
Objetivo: que sea coherente, que los nombres digan qué hay adentro y que lo diario esté a mano.

## Buenas prácticas aplicadas

- Agrupar por tarea de quien usa la app, no por área contable; cada grupo coherente con su título.
- Grupos ordenados por frecuencia (lo diario en los primeros); la configuración junta al final.
- Nombres concretos, sin jerga; un grupo no repite el nombre de su entrada.
- Visibilidad por rol (se mantiene el filtro actual por módulo / admin).
- Indicador de ubicación actual (se mantiene la flor).
- Cambiar una sola vez y bien: reestructurar rompe hábitos.

Fuentes: GitLab Pajamas "Navigation sidebar", NN/g (navegación y menús), guías de IA por tareas.

## Uso real (dicho por el usuario)

- Todos los días: ver la grilla de horarios, POS, Camarero, ventas del día, gastos.
- Cada tanto: armar la grilla, reportes.

## Enfoques

- **A. Reordenar el sidebar actual (elegido).** Cambiar la lista de grupos en `Sidebar.jsx`,
  ordenar por frecuencia, renombrar y alinear los títulos de página. Sin backend.
  (Se evaluó un bloque fijo "Día a día"; el usuario prefirió repartir esas entradas en sus grupos.)
- B. A + favoritos por usuario: requiere guardar en base; no hace falta porque lo diario es igual para todos.
- C. Menú configurable desde la base: demasiado trabajo para algo que cambia muy poco.

## Estructura — admin y usuarios con módulos

```
Inicio                                  /dashboard          (hoy "Dashboard")

▸ Ventas y caja          (abierto por defecto si no hay grupo recordado)
    Abrir POS                           /pos
    Camarero                            /camarero
    Ventas                              /sales
    Cajas y arqueos                     /cash-sessions
    Comprobantes                        /fiscal/invoices
    Conciliación Mercado Pago           /mp/reconciliation

▸ Gastos y proveedores
    Gastos                              /expenses
    Proveedores                         /suppliers

▸ Equipo
    Grilla de horarios                  /schedules
    Fichajes                            /admin-time-tracking (hoy "Gestión de Horas")
      Importar fichajes                 /import-time-tracking
    Solicitudes de ausencia             /absence-requests
    Empleados                           /employees
    Vacaciones de empleados             /vacation-periods     (módulo Schedules; antes "Vacaciones del local" en Configuración, se movió el 18/12/2026 porque es por empleado)
    Sueldos                             /payroll
      Reclamos de sueldos               /payroll-claims (hoy "Reclamos de Nóminas")

▸ Cocina y productos
    Productos                           /products
      Modificadores                     /products/modifiers
      Categorías                        /product-categories
    Recetas                             /recipes
    Insumos                             /supplies
    Stock                               /stock

▸ Clientes y promociones
    Carta digital                       /menu
      Novedades de la carta             /menu/inbox (hoy "Nuevos y alertas")
    Cafecitos                           /fidelizacion (hoy "Fidelización")
    Vouchers                            /vouchers
    Eventos                             /cena-magnolia (hoy "Cena Magnolia")

▸ Reportes
    Reportes                            /reports
    Pronósticos                         /ml-dashboard (hoy "Dashboard ML")

▸ Configuración
    Permisos                            /permissions          (admin)
    Marca                               /admin/branding       (admin, hoy "Branding")
    Horario del local                   /store-hours          (módulo Schedules, hoy oculta)
    Feriados                            /holidays             (módulo Schedules)
    Puestos y tarifas                   /job-positions        (módulo Employees)
    Categorías de gastos                /expense-categories   (módulo Expenses)
    POS e impresión                     /admin/pos-settings   (admin)
    Facturación ARCA                    /admin/fiscal         (admin)
    Mercado Pago                        /admin/mercadopago    (admin)
    Corte con Fudo                      /admin/fudo-cutover   (admin)
Mi perfil                               /profile
```

Cada entrada conserva exactamente el mismo filtro de permisos que tiene hoy (`module`, `anyModule`,
`adminOnly`); solo cambia de lugar y de nombre. "Mi perfil" pasa al final, como cierre del menú.

## Estructura — empleada (sin módulos de gestión)

```
Inicio            /dashboard
Mi grilla         /my-schedule          (hoy "Mi Horario")
Fichar            /time-tracking        (hoy "Carga de Horarios")
Mis ausencias     /my-absence-requests
Mis sueldos       /my-payrolls          (hoy "Mis Nóminas": liquidaciones y su estado)
Mis documentos    /my-documents         (hoy "Mis Recibos": todo lo cargado por ella o por admins)
Mi perfil         /profile
```

## Comportamiento visual

- Sin bloque "Día a día" (decisión del usuario, opción 2): lo diario se reparte en sus grupos,
  y los grupos se ordenan por frecuencia de uso (Ventas y caja primero).
- Todos los grupos son acordeón (uno abierto a la vez, recordado en `localStorage`,
  abierto automáticamente según la ruta). Sin grupo recordado ni ruta de grupo, abre "Ventas y caja"
  si la persona lo ve.
- Cada grupo tiene un ícono propio; ningún ícono se repite entre entradas.
- Color de acento del grupo solo en el ícono y el borde izquierdo; el texto en crema
  (regla del sistema de diseño: coral y lima no van como color de texto).
- La ruta activa resuelve el grupo por coincidencia más específica, para que `/products/modifiers`
  o `/menu/inbox` no se confundan con otra entrada.

## Títulos de página

El `<h1>` de cada página renombrada pasa a decir lo mismo que el menú (p. ej. "Fichajes",
"Pronósticos", "Mis documentos", "Horario del local", "Vacaciones de empleados", "Eventos").
No se cambian rutas, para no romper links guardados.

## Fuera de alcance

- Rutas, permisos y backend: sin cambios.
- Favoritos o menú configurable (enfoques B y C).
- `/pos/impresion`: ya se accede desde el POS; no va al menú.

## Queda a criterio de quien lo construye

- Elección concreta de íconos de lucide (sin repetir).
- Tono exacto de los colores de acento nuevos, dentro del sistema de diseño Galia.
