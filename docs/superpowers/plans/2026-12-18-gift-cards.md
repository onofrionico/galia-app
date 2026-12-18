# Plan: gift cards con monto a cargar

Spec: `docs/superpowers/specs/2026-12-18-gift-cards-design.md`.

1. Modelos `GiftCardBatch`, `GiftCard`, `GiftCardMovement` y `PaymentMethod.is_gift_card`; migración `c6b0_gift_cards` (tablas, columna, medio "Gift card", módulo `GiftCards`).
2. `services/gift_cards/ledger.py`: saldo, bloqueo, estado y reversión al anular un pago.
3. `services/gift_cards/cards.py`: tandas, detalle, búsqueda por código, habilitar (con ingreso a caja) y anular.
4. `services/gift_cards/payments.py`: cobrar una venta del POS con la tarjeta (idempotente con `client_request_id`).
5. Caja: `record_gift_card_sale`, ingresos no efectivo en el esperado del cierre, medio gift card fuera del cierre y de "pagos sin caja". `add_payment` rechaza el medio; `cancel_payment` devuelve el saldo.
6. API `routes/gift_cards.py` y tests `tests/test_gift_cards.py`.
7. Frontend: página Gift cards (tandas, habilitar, movimientos, anular, impresión), ítem en el menú y flujo en el modal de cobro del POS.
