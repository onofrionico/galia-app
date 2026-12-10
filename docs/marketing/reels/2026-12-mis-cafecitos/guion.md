# Reel: "Mis cafecitos", paso a paso

- **Campaña:** lanzamiento de Mis cafecitos (`docs/marketing/2026-12-mis-cafecitos-campana.md`), semana 2: lanzamiento público.
- **Objetivo:** explicar cómo registrarse en `/cafecitos`, sumar en la caja y canjear un premio.
- **Formato:** reel vertical 9:16 (1080×1920), 30 s, motion graphics. No hace falta filmar nada.
- **Estado:** animación lista (`reel-mis-cafecitos.mp4`).
- **Audio:** el video no tiene sonido. Agregar música de la biblioteca de Instagram en el momento de publicar (algo alegre, de unos 100 a 120 BPM).

## Guion

| Tiempo | Escena | Texto en pantalla | Animación |
|---|---|---|---|
| 0–3,4 s | **Gancho** | "¿Juntás sellos en Galia?" · "Ahora también los podés sumar en el celu ☕" | Fondo ciruela; la tarjeta de sellos de papel entra, recibe dos sellos nuevos y queda flotando. La tarjeta se celebra, no se descarta: hay clientes que la van a seguir usando |
| 3,4–6,2 s | Presentación | "Tus cafecitos, ahora en el celu" · "Sin descargar nada · Gratis" | Barrido a crema; entra el celu con la billetera y el saldo sube hasta 6 |
| 6,2–10,2 s | **Paso 1** | "Escaneá el QR" · "Está en las mesas y en la caja. O tocá ☕ Mis cafecitos en la carta." | Vista de cámara sobre el display del mostrador, línea de escaneo y aparece el link |
| 10,2–14,8 s | **Paso 2** | "Entrá con Google o con tu mail" · "Sin contraseñas: te llega un código." | Se destaca "Entrar con Google"; después se escribe el mail, "Mandame un código" y el código de 6 números |
| 14,8–18,6 s | **Paso 3** | "Contanos de vos" · "Tu nombre, tu cumple y listo. Tarda un minuto." | Se completan nombre, cumpleaños y "¿Cómo nos conociste?", se tildan las casillas y "Crear mi cuenta" |
| 18,6–23,4 s | **Paso 4** | "Mostrá tu QR en la caja" · "Cada compra suma cafecitos." | Aparece la caja con la clienta asociada, destello sobre el QR, burbujas "+1 ☕", el saldo sube de 0 a 8 y "Café gratis" se marca como disponible |
| 23,4–26,8 s | **Paso 5** | "Canjeá tu premio" · "Con 8 ☕ el café va por nuestra cuenta." | En la caja se toca "Canjear", el saldo vuelve a 0 y aparece el sello "¡Café gratis!" con la taza de Galia. "Con 10 ☕ te llevás una focaccia" |
| 26,8–30 s | **Cierre / CTA** | "Sumá cafecitos" · "Link en la bio → ☕ Mis cafecitos" · "¿Tenés la tarjeta de papel? Traela y te pasamos los sellos." | Barrido a ciruela; la taza con la flor (sin fondo, con trazos crema para que se lea sobre ciruela), el logo y un botón lima |

Las pantallas del celu copian las de la página real (`menu-site/src/cafecitos/CafecitosApp.jsx`), con los mismos textos de los botones. El QR del cartel del mostrador (paso 1) es real y lleva a https://galia-carta.onrender.com/cafecitos. El QR del celu de la clienta (paso 4) es ilustrativo, porque en la vida real es el código personal de cada cliente.

## Versión historia (15 s)

`historia-mis-cafecitos.mp4`: la misma animación con otro ritmo, pensada para historias. Se abre con `reel.html?story`.

- Saca el titular de presentación y el paso del perfil ("Contanos de vos"); los pasos quedan en 4: QR, ingreso, caja y canje.
- Los carteles de PASO y los titulares bajan un poco para que no los tape el encabezado de las historias.
- El cierre dice "Tocá el link ☕ Mis cafecitos": al subirla, agregar el sticker de link a https://galia-carta.onrender.com/cafecitos debajo del texto de la tarjeta de papel.
- Los cortes están en la constante `STORY_CUTS` del script.

## Texto sugerido para la publicación

> ¿Juntás sellos en Galia? ☕ Ahora también podés sumar tus cafecitos en el celu.
> 1. Escaneá el QR de la mesa o de la caja (o entrá desde el link de la bio).
> 2. Entrá con Google o con tu mail, sin contraseñas.
> 3. Mostrá tu QR cada vez que pagás y sumá.
> Con 8 cafecitos, el café va por nuestra cuenta. ¿Tenés la tarjeta de papel? Traela y te pasamos los sellos.

## Cómo editarlo y volver a exportarlo

`reel.html` es la animación: se abre en el navegador y se reproduce en bucle. Los textos están en el HTML y los tiempos de cada escena en la constante `S` del script.
Para volver a exportar el MP4: `node docs/marketing/reels/2026-12-mis-cafecitos/render.js` (y con `--story` la versión historia) (necesita Playwright con Chromium y ffmpeg). Renderiza cuadro a cuadro con `window.seek(t)` y arma el video a 30 fps.

Usa el sistema de diseño Galia: paleta `mg` (ciruela `#673b4c`, crema `#edece4`, arena, terracota `#dd8c76`, lima `#cbd159`), Anton para titulares y DM Sans para el texto, con el logo y las flores de `menu-site/public`.
