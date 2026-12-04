# Reordenamiento del sidebar — diseño corto

Fecha: 2026-12-04 · Rama: `feature/sidebar-reorden`

## Por qué

El sidebar creció módulo a módulo: "Finanzas" tiene 14 entradas que mezclan operación diaria,
promociones, contabilidad y sueldos; hay grupos con una entrada del mismo nombre ("Carta › Carta"),
nombres poco claros ("Dashboard ML", "Gestión de Horas", "Mis Recibos") y páginas sin entrada.
Objetivo: que sea coherente, que los nombres digan qué hay adentro y que lo diario esté a mano.

## Buenas prácticas aplicadas

- Agrupar por tarea de quien usa la app, no por área contable; cada grupo coherente con su título.
- Lo de uso diario arriba y sin desplegar; la configuración junta al final.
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
  agregar un bloque "Día a día" fijo, renombrar y alinear los títulos de página. Sin backend.
- B. A + favoritos por usuario: requiere guardar en base; no hace falta porque lo diario es igual para todos.
- C. Menú configurable desde la base: demasiado trabajo para algo que cambia muy poco.

## Estructura — admin y usuarios con módulos

```
Inicio                                  /dashboard          (hoy "Dashboard")

DÍA A DÍA  (siempre visible, sin acordeón)
  Grilla de horarios                    /schedules
  Abrir POS                             /pos
  Camarero                              /camarero
  Ventas                                /sales
  Gastos                                /expenses

▸ Caja y cuentas
    Cajas y arqueos                     /cash-sessions
    Comprobantes                        /fiscal/invoices
    Conciliación Mercado Pago           /mp/reconciliation
    Proveedores                         /suppliers

▸ Equipo
    Fichajes                            /admin-time-tracking (hoy "Gestión de Horas")
      Importar fichajes                 /import-time-tracking
    Solicitudes de ausencia             /absence-requests
    Empleados                           /employees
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
    Vacaciones del local                /vacation-periods     (módulo Schedules, hoy oculta)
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

- "Día a día" es una lista plana con un rótulo chico en mayúsculas; no se pliega.
  Se muestra solo con las entradas que la persona puede ver; si no ve ninguna, no aparece.
- Los demás grupos siguen siendo acordeón (uno abierto a la vez, recordado en `localStorage`,
  abierto automáticamente según la ruta).
- Cada grupo tiene un ícono propio; ningún ícono se repite entre entradas.
- Color de acento del grupo solo en el ícono y el borde izquierdo; el texto en crema
  (regla del sistema de diseño: coral y lima no van como color de texto).
- La ruta activa resuelve el grupo por coincidencia más específica, para que `/products/modifiers`
  o `/menu/inbox` no se confundan con otra entrada.

## Títulos de página

El `<h1>` de cada página renombrada pasa a decir lo mismo que el menú (p. ej. "Fichajes",
"Pronósticos", "Mis documentos", "Horario del local", "Vacaciones del local", "Eventos").
No se cambian rutas, para no romper links guardados.

## Fuera de alcance

- Rutas, permisos y backend: sin cambios.
- Favoritos o menú configurable (enfoques B y C).
- `/pos/impresion`: ya se accede desde el POS; no va al menú.

## Queda a criterio de quien lo construye

- Elección concreta de íconos de lucide (sin repetir).
- Texto exacto del rótulo "Día a día" y su estilo, dentro del sistema de diseño Galia.
