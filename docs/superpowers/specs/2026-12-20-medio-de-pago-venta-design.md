# Medio de pago de una venta: desplegable en Ventas

## Pedido

Agustin (20/12/2026): al cargar o editar una venta en **Ventas**, el medio de pago era un campo de texto libre. Tiene que ser un desplegable.

## Qué se usaba (galia-db, 20/12/2026, solo lectura)

- Ventas del POS (`source='galia'`): Efectivo, MercadoPago, Getnet Santander, Débito, Cuenta Dni. Salen de `payment_methods`.
- Ventas de Fudo (`source='fudo'`, hasta el 30/11): Mercado pago, Efectivo, Getnetsantander, Online Pedidos Ya, Efectivo Pedidos Ya, Mixto, Cuenta dni y combinaciones como "Efectivo-Mercado pago".
- No había ventas cargadas a mano con nombres propios.

## Decisión

- Las opciones son los **medios activos del POS** (`payment_methods.is_active`, en el orden de POS > Medios de pago), **sin Gift card** (se cobra solo por el canje), más **Mixto** al final. Así Ventas usa los mismos nombres que el POS y los filtros y reportes no se parten en variantes ("Mercado pago" / "MercadoPago").
- "Sin especificar" sigue siendo posible (guarda `NULL`).
- Endpoint `GET /api/v1/sales/payment-methods` (módulo Ventas): `{'medios_pago': [...]}`.
- El backend valida en `POST /sales` y `PUT /sales/<id>`: si el medio no está en la lista responde 400 "Elegí un medio de pago de la lista".
- **Valores viejos:** no se migran ni se renombran. Las ventas de Fudo conservan su texto. Al editar una venta cuyo medio no está en la lista, el desplegable lo muestra como "<nombre> (cargado antes)" y el backend acepta guardarlo sin cambios. Para cambiarlo hay que elegir uno de la lista.
- La importación de CSV y la sincronización con Fudo no cambian: traen el nombre que trae Fudo.

## Fuera de alcance

- El medio de pago de **Gastos** sigue siendo texto libre.
