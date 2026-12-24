import { formatMoney, formatQuantity } from './money'

const LABELS = {
  opened: 'Abrió la venta',
  item_added: 'Agregó',
  item_deleted: 'Borró un pendiente',
  item_cancelled: 'Anuló un ítem',
  item_note: 'Cambió la nota',
  item_quantity: 'Cambió la cantidad',
  item_merged: 'Juntó renglones iguales',
  batch_confirmed: 'Confirmó una tanda',
  bill_requested: 'Pidió la cuenta',
  reopened: 'Reabrió',
  discount_added: 'Aplicó un descuento',
  discount_cancelled: 'Quitó un descuento',
  voucher_redeemed: 'Canjeó un voucher',
  payment_added: 'Cobró',
  payment_cancelled: 'Anuló un pago',
  payment_method_changed: 'Cambió el medio de pago',
  closed: 'Cerró la venta',
  cancelled: 'Anuló la venta',
  moved: 'Movió de mesa',
  split_out: 'Separó ítems a otra cuenta',
  split_in: 'Recibió ítems de otra cuenta',
  waiter_changed: 'Cambió el mozo',
  point_order_created: 'Envió un cobro al Point',
  point_order_canceled: 'Canceló el cobro en el Point',
  point_order_finished: 'Terminó el cobro en el Point',
  kitchen_ready: 'La cocina marcó listo',
  kitchen_recalled: 'La cocina volvió a preparación',
  kitchen_delivered: 'Entregó lo listo',
}

export const eventLabel = (type) => LABELS[type] ?? type

export function eventDetail(event) {
  const p = event.payload ?? {}
  const parts = []
  if (p.product) parts.push(p.quantity ? `${formatQuantity(p.quantity)} × ${p.product}` : p.product)
  if (p.method) parts.push(p.method)
  if (p.method_from && p.method_to) parts.push(`${p.method_from} → ${p.method_to}`)
  if (p.amount !== undefined && p.amount !== null) parts.push(formatMoney(p.amount))
  if (p.note) parts.push(`Nota: ${p.note}`)
  if (p.reason) parts.push(`Motivo: ${p.reason}`)
  if (p.station) parts.push(p.station)
  return parts.join(' · ')
}
