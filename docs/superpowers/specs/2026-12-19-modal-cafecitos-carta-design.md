# Aviso de Mis cafecitos al abrir la carta

## Qué
Quien escanea el QR y abre la carta (`/`) ve primero un aviso (modal) que invita a registrarse en Mis cafecitos.

## Diseño
Sale del flyer "Cafecitos Galia - publicidad" (sistema de diseño Galia 2): fondo ciruela `#673b4c`, logo crema (`/magnolia/galia-crema.png`), "Un lugar para todos", título "Cafecitos", "Tomá un cafecito con nosotros.", la ilustración de la máquina de espresso con flores (`/brand/cafecitos-espresso.svg`, la misma del flyer) y la pastilla lima `#DDD61F`. Se agrega la línea de Mis cafecitos: "Cada compra en Galia suma cafecitos. Juntalos y canjealos por premios en la caja." La dirección y el horario del flyer no van, porque quien abre la carta ya está en el local.

## Comportamiento
- **Registrate en Mis cafecitos:** lleva a `/cafecitos`.
- **Ver la carta**, la cruz, tocar afuera o Escape: cierran el aviso.
- Sale **una sola vez por dispositivo**: después de cerrarlo o de ir a registrarse no vuelve (`localStorage` `galia.carta.cafecitosPromo`).
- No sale si el navegador ya tiene sesión de Mis cafecitos (`galia.cafecitos.token`).
- Sin `localStorage` (modo privado) sale en cada visita y no rompe nada.

Lógica: `menu-site/src/lib/cafecitosPromo.js`. Vista: `menu-site/src/components/CafecitosPromo.jsx`.
