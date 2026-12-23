# Mis cafecitos: tarjeta de sellos

Rediseño de la página pública de Mis cafecitos (`menu-site/src/cafecitos/CafecitosApp.jsx`, `/cafecitos`). Agustin eligió la propuesta "Tarjeta de sellos" entre tres maquetas (tarjeta de sellos, como la carta, camino de flores).

## Por qué

La página usaba la paleta vieja (crema #F5F1EA, ciruela #5C2E46, DM Sans), el QR ocupaba media pantalla aunque solo se usa al pagar, los premios eran una lista de texto y no se veía cuánto faltaba para el próximo.

## Qué cambia

- **Sistema de diseño Galia 2**, igual que el aviso de la carta (`CafecitosPromo.jsx`): bordó `#673B4C` (`mg-plum`), lima `#DDD61F`, salmón `#D98875`, crema `#F9F9F9`, beige `#EFE9DC`. Títulos en Anton (ROBUCK, la letra del manual 2027, no está cargada), texto en Poppins.
- **Tarjeta de sellos:** tarjeta bordó con el saldo y un sello por cafecito hacia el próximo premio (el más barato que todavía no alcanza, `nextGoal`). Si ese premio cuesta más de 20, la tarjeta muestra 10 sellos que se llenan en proporción (`stamps`). Si alcanza para todos, muestra el más caro lleno.
- **QR detrás de un botón:** si `show_qr` está prendido, un botón lima abre el QR en un diálogo (Escape o × lo cierran). Si está apagado, se ve el aviso de decir el nombre en la caja.
- **Premios:** "Ya podés canjear" con el estado del momento (`available_now`: "Listo para canjear" o "Hoy no se canjea", con los días y horarios), y "Próximos premios" ordenados por costo con barra de progreso.
- **Movimientos:** los últimos 3, con "Ver todos".
- **Mis datos:** tarjeta al final; el círculo con la inicial arriba a la derecha lleva ahí.
- **Entrada sin cuenta:** cabecera bordó con el logo crema y la máquina de espresso, "Cómo funciona" en tres pasos y el ingreso con Google o mail. El flujo de código y alta no cambia.

No cambia el backend ni la API.
