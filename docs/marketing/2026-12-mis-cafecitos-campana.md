# Campaña de lanzamiento de "Mis cafecitos"

Fecha: 2026-12-03
Base: el programa ya está construido (ver `docs/superpowers/specs/2026-11-06-fidelizacion-design.md`). Este documento trata de cómo hacerlo conocer, desde dónde entra la gente y qué hace el equipo en la caja.

## 1. Qué queremos lograr

Pasar de la tarjeta de sellos de papel al programa digital, para empezar a saber quién vuelve, cada cuánto y cuánto gasta.

**Metas para las primeras 8 semanas** (se miden con los reportes del módulo Fidelización):

| Meta | Cómo se mide | Objetivo sugerido |
|---|---|---|
| Clientes registrados | listado de clientes | 300 al final de la semana 8 |
| Ventas con cliente asociado | reporte 5.4 (registrados vs. no registrados) | 25 % de las ventas del POS |
| Clientes activos | reporte 5.1 (activos en 30 días) | 60 % de los registrados |
| Primeros canjes | reporte 5.2 | al menos 50 canjes |
| Tarjetas de papel migradas | ajustes con motivo "sellos de tarjeta de papel" | la mayoría de las tarjetas que están en uso |

Los números son un punto de partida: hay que ajustarlos al volumen real de ventas de Galia después de la semana 2.

## 2. El mensaje

Una sola idea, repetida en todos lados:

> **Cada compra en Galia suma cafecitos. Juntalos y canjealos por premios. Entrás con Google o con tu mail, sin descargar nada.**

Tres argumentos de apoyo:

1. **Es más fácil que la tarjeta de papel:** no se pierde, no se moja, está en el celular.
2. **Suma con todo, no solo con el café:** cualquier producto que tenga cafecitos cargados.
3. **Tus sellos de papel no se pierden:** traé tu tarjeta y te los pasamos.

Premios de lanzamiento (los de la spec): **café gratis = 8 cafecitos, focaccia = 10**. Conviene que en todas las piezas aparezca un premio concreto ("con 8 cafecitos, el café va por nuestra cuenta"), no solo "premios".

## 3. Desde dónde entra la gente

Todo lleva a una sola dirección: **la página `/cafecitos` de la carta** (hoy `https://galia-carta.onrender.com/cafecitos`, o el dominio propio de la carta si lo tiene). No hay app para descargar.

### Ya existe en el código

| Punto de acceso | Dónde está | Qué ve el cliente |
|---|---|---|
| Botón "☕ Mis cafecitos" en la carta digital | pie de la carta (`menu-site/src/components/Footer.jsx`) | lo ve cualquiera que escanea el QR de la mesa para mirar la carta |
| Botón "Mis cafecitos" en la página de links | `/links` (la que reemplaza al Linktree, va en la bio de Instagram) | lo ve quien entra desde Instagram |
| La página `/cafecitos` directa | `menu-site/cafecitos.html` | entrar con Google o con un código por mail, saldo, QR, premios, movimientos, "Mis datos" |

### Hay que producirlo (piezas físicas, sin código)

| Pieza | Dónde va | Qué dice |
|---|---|---|
| **Display de mostrador** (A5 o A4 con QR grande) | al lado del POS, a la altura de los ojos de quien paga | "¿Ya tenés tus cafecitos? Escaneá, entrá con Google y sumá con esta compra" |
| **Sticker / tent card de mesa** | en cada mesa, junto al QR de la carta | "Mientras mirás la carta, sumá cafecitos" + QR a `/cafecitos` |
| **Vinilo o cartel de vidriera** | puerta de entrada | "Nuevo: tus cafecitos en el celular" |
| **Sello o sticker para la tarjeta de papel** | se pega o sella en cada tarjeta que entregamos o completamos | "Pasate a digital: tus sellos no se pierden" + QR |

El QR de las piezas físicas apunta a `/cafecitos?src=mostrador`, `?src=mesa`, `?src=vidriera`, `?src=tarjeta` (ver §8: hoy ese parámetro no se registra, pero dejarlo impreso desde el principio permite medir más adelante sin reimprimir).

### Canales digitales

| Canal | Acción |
|---|---|
| **Instagram – feed** | post de lanzamiento (carrusel: qué es, cómo entrar en 3 pasos, premios, "traé tu tarjeta de papel") |
| **Instagram – stories** | 1 por semana durante el primer mes: tutorial en video del registro, cliente real mostrando su QR, "faltan 2 para tu café gratis", recordatorio de pasar la tarjeta de papel. Guardarlas en un destacado "Cafecitos" |
| **Instagram – bio** | ya apunta a `/links`; mover "Mis cafecitos" a segundo lugar (ya está) y mencionarlo en el texto de la bio |
| **WhatsApp** | estado de WhatsApp el día del lanzamiento; agregar el link en el mensaje de bienvenida o respuesta rápida del WhatsApp Business |
| **Perfil de Google (Maps)** | publicación de "Novedad" con el link a `/cafecitos` |
| **Mails de la cena Magnolia** | una línea al pie de los mails de confirmación: "¿Ya sumás cafecitos?" (ver §8) |

## 4. Cómo se registra el cliente (el recorrido)

1. Escanea el QR (mostrador, mesa, vidriera) o toca "Mis cafecitos" en la carta o en `/links`.
2. Elige cómo entrar:
   - **"Entrar con Google"**, o
   - **con su mail:** lo escribe, le llega un código de 6 números y lo pone. Sin contraseñas.
3. La primera vez completa un formulario corto: nombre y apellido (si entró con mail), **cumpleaños** (opcional), **¿cómo nos conociste?**, teléfono (opcional), acepta los términos y, si quiere, tilda recibir promociones por mail.
4. Ve su saldo y **su QR personal**. Si no cargó el cumpleaños o cómo nos conoció, la sección "Completá tus datos" se lo recuerda.
5. En la caja muestra el QR (o dice su nombre) y la compra suma sola cuando se cierra la venta.

Tarda alrededor de un minuto. Lo ideal es que pase **mientras espera su pedido**, no frenando la fila.

Si alguien entra con Google y otro día con un código al mismo mail, es la misma cuenta.

**Quien no tiene smartphone** sigue con la tarjeta de papel, como hasta ahora. No se lo empuja.

### Qué datos juntamos y para qué

| Dato | Para qué sirve | Dónde se ve |
|---|---|---|
| Cumpleaños | saludar (y, si se decide, regalar algo) en el mes del cumpleaños | Fidelización → Reportes → "Cumpleaños de <mes>" |
| ¿Cómo nos conociste? | saber qué canal trae clientes (Instagram, recomendación, la puerta, Google) y dónde invertir | Fidelización → Reportes → "Registros" |
| Google o mail | ver cuánta gente usa cada forma de entrar | Fidelización → Reportes → "Registros" |
| Teléfono, consentimiento de promociones | contactar a quien aceptó | ficha del cliente |

Usar los datos solo para lo que el cliente aceptó: las promociones por mail van únicamente a quien tildó esa casilla.

## 5. Qué hace el equipo en la caja

El equipo es el canal más importante: la mayoría de los registros va a salir de una pregunta en la caja.

### Guion del barista (cajero)

- Al cobrar, a todos: **"¿Sumás cafecitos?"**
  - **Sí, ya está registrado:** escanear su QR o buscarlo por nombre con el botón **"Cliente"** en la venta. Decirle cuánto suma: "Con esto llegás a 6, te faltan 2 para el café gratis".
  - **No sabe qué es:** "Es nuestra tarjeta de sellos pero en el celu. Escaneá este QR [señala el display], entrás con Google y la próxima compra ya suma." Si no hay fila, esperar y asociarlo a esta misma venta.
  - **Tiene tarjeta de papel:** "Registrate y te pasamos los sellos que tenés." (ver abajo)
- Si al cliente le alcanza para un premio, avisarle: "Te alcanza para un café gratis, ¿lo usás ahora?" → botón **"Canjear"**.

Solo la caja (permiso POS) ve "Cliente" y "Canjear"; los mozos no. Si un cliente le pregunta a un mozo, el mozo lo deriva a la caja.

### Pasar los sellos de papel

El barista **no** puede cargar saldo; lo hace un admin del módulo Fidelización con un ajuste manual (motivo "sellos de tarjeta de papel"). Para que no se trabe:

- El barista recibe la tarjeta, escribe atrás el **nombre o mail** con el que se registró el cliente, y la guarda en una **caja de "tarjetas para migrar"** al lado del POS.
- Un admin carga los ajustes **una vez por día** (al cierre) y destruye o marca las tarjetas pasadas.
- Al cliente se le dice: "Para mañana ya los tenés en el celu."
- Fecha límite sugerida para aceptar tarjetas de papel: **8 semanas** después del lanzamiento. A partir de ahí, las tarjetas nuevas dejan de entregarse (salvo a quien no puede usar Google).

### Antes de lanzar: capacitación (30 minutos)

- Cada barista se registra él mismo con su Google y prueba todo el recorrido del cliente.
- Practicar en una **venta de práctica** (no suma ni descuenta): buscar cliente, escanear QR, canjear.
- Repasar el guion y la caja de tarjetas para migrar.

## 6. Cronograma

| Semana | Qué pasa |
|---|---|
| **0 – Preparación** | Checklist técnico (§7). Imprimir piezas. Capacitar al equipo. Equipo y amigos se registran (prueba real). |
| **1 – Lanzamiento suave** | Solo en el local: display de mostrador, stickers de mesa, guion en la caja. Sin redes todavía, para encontrar problemas con poca gente. |
| **2 – Lanzamiento público** | Post y stories en Instagram, estado de WhatsApp, publicación en Google. Vidriera. |
| **3–4 – Empuje** | Stories semanales. Story con el primer cliente que canjeó (con su permiso). Recordar "traé tu tarjeta de papel". Revisar números (reporte 5.4) y ajustar metas. |
| **5–8 – Sostener** | Seguir preguntando en caja (que no se pierda el hábito). Aviso del cierre de la tarjeta de papel en la semana 6. Balance al final de la semana 8. |
| **Después** | Mails a inactivos con promociones (solo a quienes dieron consentimiento; hoy no está construido, ver §8). |

### Ideas opcionales para el lanzamiento

- **Saludo de cumpleaños:** con el reporte "Cumpleaños de <mes>", a principio de mes mandar un saludo (por WhatsApp o mail, a quien aceptó promociones) y, si se decide, un café de regalo con un ajuste manual de 8 cafecitos.

- **Bonus de bienvenida** (por ejemplo, +2 cafecitos al registrarse): ayuda mucho a que la primera visita ya "valga". Hoy no es automático; habría que hacerlo con ajustes manuales (pesado) o agregarlo al código (§8). Decidirlo antes de imprimir las piezas.
- **Semana doble:** que durante la semana 2 algún producto dé el doble de cafecitos. Se hace cambiando la configuración del producto y volviéndola atrás; queda en el historial de cambios.

## 7. Checklist antes de lanzar

Pendientes que la spec ya marcaba como tarea del dueño (§11 de la spec), más los de la campaña:

- [ ] Mail de Galia (SMTP) configurado en el backend: es el mismo que usa la cena Magnolia y lo necesita el ingreso con código por mail. Probar que el código llega y no cae en spam.
- [ ] OAuth Client ID de Google creado y cargado como variable de entorno (`VITE_GOOGLE_CLIENT_ID` en la carta y la del backend). Sin esto, la página ofrece solo el ingreso con mail.
- [ ] Texto de términos del programa y del consentimiento de promociones redactado y publicado.
- [ ] Cafecitos cargados en los productos (al menos todas las bebidas y lo más vendido).
- [ ] Premios iniciales cargados y activos (café = 8, focaccia = 10).
- [ ] Período de cliente activo configurado (default 30 días).
- [ ] Probado de punta a punta en producción: registrarse, comprar, ver el saldo, canjear.
- [ ] Probar el escaneo del QR con la cámara del dispositivo de la caja con poca luz y en pantallas con brillo bajo.
- [ ] Piezas impresas con QR verificado (escanearlo con 2 o 3 celulares distintos).
- [ ] Caja de "tarjetas para migrar" en el mostrador y un admin asignado para cargarlas.

## 8. Mejoras chicas de código que ayudan a la campaña (opcionales)

Ninguna es necesaria para lanzar, pero cada una suma:

1. **Línea en el ticket impreso.** Agregar al pie del ticket (`receipt_document` en `backend/app/services/pos/print_documents.py`) algo como "Sumá cafecitos: <carta>/cafecitos". Si la venta tenía cliente, mostrar "Sumaste N cafecitos · saldo M".
2. **Vista previa al compartir el link.** `menu-site/cafecitos.html` no tiene etiquetas `og:title` / `og:description` / `og:image` (la página de links sí). Sin ellas, el link compartido por WhatsApp o Instagram se ve pelado.
3. **Medir de dónde viene cada registro.** Guardar el parámetro `?src=` con el que el cliente llegó a `/cafecitos` al momento de registrarse, para saber qué pieza funciona (mostrador, mesa, Instagram, etc.).
4. **Bonus de bienvenida automático** al registrarse, configurable desde el módulo (si se decide hacerlo, §6).
5. **Línea en los mails de Magnolia** invitando a sumar cafecitos.
6. **Mails a inactivos** (ya se guarda el consentimiento; la spec lo dejó fuera de esta etapa).

## 9. Riesgos y cómo evitarlos

| Riesgo | Qué hacer |
|---|---|
| Registrarse frena la fila en hora pico | Que el cliente se registre mientras espera; si hay fila, no asociar a esta venta y que suma en la próxima. |
| El equipo deja de preguntar después de la primera semana | Mirar el reporte 5.4 cada semana con el equipo; celebrar cuando sube. |
| Clientes de papel sienten que pierden sus sellos | Mensaje claro "tus sellos no se pierden" y migración en 24 h. |
| Errores de saldo generan desconfianza | Todo movimiento tiene origen y se ve en "Movimientos" en el celular del cliente; ante un reclamo, el admin revisa el historial y corrige con un ajuste con motivo. |
| Google Sign-In no anda en algún navegador interno (por ejemplo, el navegador de Instagram) | Está la opción de entrar con mail, que funciona en cualquier navegador. Igual probarlo antes del lanzamiento público. |
