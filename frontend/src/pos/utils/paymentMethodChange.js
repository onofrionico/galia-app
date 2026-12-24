// Qué pagos de una venta cerrada se pueden pasar a otro medio y a cuáles.
// El backend valida igual: además rechaza los pagos facturados y las señas de reserva.

const giftCardIds = (methods) => new Set(methods.filter((m) => m.is_gift_card).map((m) => m.id))

// Motivo por el que el pago no se puede cambiar, o null si se puede.
export function lockedReason(payment, methods = []) {
  if (!payment.is_active) return 'Anulado'
  if (giftCardIds(methods).has(payment.payment_method_id)) return 'Gift card'
  if (payment.mp_payment_id) return 'Cobro de Mercado Pago'
  return null
}

// Medios a los que se puede pasar el pago: activos, sin Gift card y distintos del actual.
export function targetMethods(payment, methods = []) {
  return methods.filter((m) => m.is_active !== false && !m.is_gift_card && m.id !== payment.payment_method_id)
}
