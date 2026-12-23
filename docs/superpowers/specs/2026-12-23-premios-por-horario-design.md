# Premios de cafecitos por días, franja horaria y período — diseño

**Fecha:** 2026-12-23

## Para qué

Agustin quiere activar premios solo algunos días y horarios, durante un período. Su ejemplo: **las focaccias
cuestan 4 cafecitos de lunes a jueves entre las 13 y las 16 h, desde el 23/12/2026 hasta el 1/3/2027.** Sirve para
mover gente a los horarios flojos (de 13 a 15 h de lunes a viernes es el valle de ventas).

## Decisión

La ventana es **de disponibilidad del premio**: fuera de sus días, su franja o su período, el premio no se canjea.
No es un segundo precio del mismo premio. Para el ejemplo se crea un premio "Focaccia" de 4 cafecitos con esa
ventana (hoy no hay un premio de focaccia). Si algún día se quiere la misma cosa a otro costo fuera de la ventana,
se cargan dos premios, cada uno con su ventana.

## Reglas

- Cada premio (`loyalty_rewards`) suma cinco campos, todos opcionales. Todo vacío = se canjea siempre, como antes.
  - `available_weekdays`: días ISO separados por coma (`1,2,3,4` = lunes a jueves). Vacío o los siete = todos.
  - `available_from` / `available_until`: franja horaria. Desde incluido, hasta **excluido** (a las 16:00 ya no).
    Van las dos o ninguna, y el fin tiene que ser después del inicio (no hay franjas que crucen la medianoche).
  - `starts_on` / `ends_on`: período, **las dos fechas incluidas** (el 1/3 se canjea). Cualquiera puede faltar.
- Todo se evalúa con la **hora de Argentina** y el día del calendario, no con el día comercial de la caja.
- **Caja:** la lista de premios muestra los que no terminaron su período. Los que están fuera de su ventana salen
  en gris con "Solo lun a jue · de 13 a 16 h · …" y el botón Canjear deshabilitado. El backend rechaza el canje
  fuera de la ventana con "Focaccia se canjea solo …" (`schedule.require_available`), antes de tocar el saldo.
- **Carta (Mis cafecitos):** los premios con ventana muestran debajo "Solo lun a jue · de 13 a 16 h · hasta
  1/3/2027". Los que ya terminaron no se muestran.
- **Admin (Fidelización > Premios):** columna "Cuándo" y botón "Horario" en cada premio (días, desde/hasta las,
  desde/hasta el día, "Sin límite"). El alta de un premio tiene la misma sección, opcional. Los premios vencidos
  siguen en el admin como "Terminó (…)". Cada cambio queda en el historial (`loyalty_change_log`).
- Un canje ya hecho no cambia si después se edita la ventana; anular un canje funciona igual a cualquier hora.

## Código

- Reglas, textos y validación: `backend/app/services/loyalty/schedule.py`.
- Migración `c6c3_loyalty_reward_schedule` (columnas nulas; los premios existentes no cambian).
- Tests: `backend/tests/test_loyalty_reward_schedule.py` (el ejemplo de las focaccias vive solo ahí).
- Front: `frontend/src/components/loyalty/rewardSchedule.js` y `RewardsTab.jsx`, `frontend/src/pos/loyalty/RedeemModal.jsx`,
  `menu-site/src/cafecitos/labels.js` y `CafecitosApp.jsx`.
