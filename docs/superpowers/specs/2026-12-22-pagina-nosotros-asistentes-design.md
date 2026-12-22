# Página /nosotros para Google y asistentes de IA

## Por qué
La carta (`/`) se arma con JavaScript: un buscador o un asistente de IA que no ejecuta JavaScript ve una página vacía, y la ficha de Google lleva a Instagram, que pide iniciar sesión. Así los asistentes no tienen de dónde sacar qué ofrece Galia (espacio de juegos, keto y sin TACC, almuerzos).

## Qué hace
- `/nosotros` (`menu-site/nosotros.html`): página en HTML estático con descripción, horarios, horarios especiales, dirección, contacto, qué ofrecemos y la carta **sin precios** (nombres de productos por grupo y categoría).
- Datos estructurados schema.org (`CafeOrCoffeeShop`) en `/nosotros` y en `/`.
- `llms.txt`, `sitemap.xml` y `robots.txt` en la raíz del sitio.
- Todo lo arma en el build el plugin `menu-site/vite-plugin-seo.js` con los datos de `menu-site/src/seo/business.js` y la carta publicada (`VITE_MENU_URL`). Si la carta no responde, el build sigue y la página sale sin la lista de productos.

## Reglas
- `business.js` tiene que coincidir con la ficha de Google Maps: mismo nombre, dirección, teléfono y horarios.
- Los horarios especiales solo se publican si la fecha no pasó al momento del build.
- La lista de productos se actualiza en cada deploy de `galia-carta`, no cada vez que se publica la carta. Los precios no van, para que no queden viejos.
- Nada de texto oculto ni instrucciones dirigidas a asistentes: todo lo que está en los datos estructurados se ve en la página.
