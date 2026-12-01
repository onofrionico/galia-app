# Cena Magnolia: menú infantil

## Por qué
Familias que quieren venir con chicos a la cena del 11/12. Hoy cada comensal paga el menú adulto ($55.000) y elige entrada y principal.

## Decisiones del usuario
1. El menú infantil tiene **precio fijo propio**, editable desde Galia (no hardcodeado).
2. El niño **elige entre opciones infantiles** que se cargan desde Galia (ej. "Milanesa con papas").
3. El niño **ocupa un lugar** del turno como cualquier comensal (15 por turno, 50 total).

## Diseño
- `dinner_events.kids_menu_price` (nullable). Sin precio o sin opciones infantiles activas, la landing no ofrece menú infantil.
- Nuevo tipo de plato `infantil` en `dinner_options` (no es obligatorio para abrir reservas).
- `dinner_guests.is_child` (default false) y `starter_option_id` pasa a nullable: el niño guarda su plato en `main_option_id` (curso `infantil`), sin entrada y sin maridaje (el backend lo fuerza a false). Sí tiene sin TACC, vegetariano y alergias.
- Precio: adultos × `menu_price` + niños × `kids_menu_price` + maridajes. Seña 50% del total, como hoy.
- Landing: en cada comensal un interruptor "Es menú infantil"; al activarlo se reemplazan entrada/principal por la elección del plato infantil y se oculta el maridaje. La tarjeta de precios muestra el precio infantil; el resumen separa "menús completos" y "menús infantiles".
- Mail, reservas y cocina: el niño se muestra como "Menú infantil: <plato>"; cocina suma un conteo "Menú infantil".
- Galia › Cena Magnolia › Menú: tercera columna "Menú infantil" y campo "Precio del menú infantil", con historial de cambios como el resto.
- Migración `c2a0_dinner_kids_menu` sobre `c1a0`, solo agrega columnas y afloja un NOT NULL: no toca datos.

## Enfoques considerados
- Guardar al niño en tablas aparte: descartado, duplica reservas/cocina/mail.
- Reutilizar `main_option_id` con curso `infantil` (elegido): cambio mínimo y todo el resto sigue funcionando.
