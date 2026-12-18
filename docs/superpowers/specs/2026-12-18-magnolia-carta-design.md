# Carta de la noche de la cena Magnolia

## Qué es

Una página pública, `/magnolia/carta`, con la carta de la cena con Magnolia Cocina: lo que se sirve esa noche, para el QR de las mesas o para mandar el link. Es aparte de `/magnolia`, que es la landing de reservas.

## Cómo funciona

- Sale de la misma API pública que la landing (`GET /api/public/dinner/magnolia`, la edición actual de la serie). No hay endpoint ni migración nuevos.
- Los platos son las opciones cargadas en Galia (Cena Magnolia). Si se corrige un nombre ahí, la carta se actualiza sola.
- Arriba, un recuadro con el precio del menú completo por persona y qué incluye (entrada, principal, bebida, postre, café y agua libre, según lo cargado), el maridaje opcional y el menú infantil con sus precios (`menuSteps` en `carta.js`).
- Secciones, solo si tienen platos: Cortesía, Entradas, Principales, Postres, Bebidas (bebida incluida, agua libre y café según `includes`), Vegetariano, Sin TACC (entrada, principal, postre) y Menú infantil (entrada, principal, postre).
- No deja reservar.
- Un plato sin descripción se parte en la primera coma: lo de antes es el título y lo de después, el detalle (`src/magnolia/carta/carta.js`).

## Archivos

`menu-site/magnolia-carta.html`, `menu-site/src/magnolia/carta/`, la entrada en `vite.config.js` y el rewrite `/magnolia/carta` en `render.yaml`. Sin el rewrite, la página también abre en `/magnolia-carta.html`.
