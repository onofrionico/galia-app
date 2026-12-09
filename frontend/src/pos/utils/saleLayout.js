// Qué acciones se muestran visibles en el panel de venta y en qué orden.
// Los permisos ya vienen resueltos en `saleActions` / `itemActions` (permissions.js).

const FOOTER_CHIPS = [
  { key: 'discount', label: 'Descuento', danger: false },
  { key: 'dinnerDeposit', label: 'Seña de reserva', danger: false },
  { key: 'printBill', label: 'Precuenta', danger: false },
  { key: 'move', label: 'Mover de mesa', danger: false },
  { key: 'split', label: 'Dividir la cuenta', danger: false },
  { key: 'close', label: 'Cerrar con saldo 0', danger: false },
  { key: 'cancelSale', label: 'Anular la venta', danger: true },
]

const ITEM_BUTTONS = [
  { key: 'remove', label: 'Borrar', danger: true },
  { key: 'discount', label: 'Descuento al ítem', danger: false },
  { key: 'cancel', label: 'Anular', danger: true },
]

export const footerChips = (actions) => FOOTER_CHIPS.filter(({ key }) => actions[key])

export const itemButtons = (actions) => ITEM_BUTTONS.filter(({ key }) => actions[key])

// Renglones confirmados del ticket en pantalla: el mismo producto (variante, modificadores, precio y nota)
// va junto aunque se haya pedido en tandas distintas. Los anulados quedan cada uno en su renglón.
export function groupTicketItems(items) {
  const groups = new Map()
  for (const item of items) {
    const key = item.status === 'cancelled'
      ? `cancelled:${item.id}`
      : [item.product_variant_id, item.modifiers.map((m) => m.option_id).sort((a, b) => a - b).join(','),
        item.unit_price, item.modifiers_total, item.note ?? '', item.is_redemption ? 'r' : ''].join('|')
    groups.set(key, [...(groups.get(key) ?? []), item])
  }
  return [...groups.values()].map((group) => ({
    key: group.map((i) => i.id).join('-'),
    items: group,
    quantity: group.reduce((sum, i) => sum + Number(i.quantity), 0),
    lineTotal: group.reduce((sum, i) => sum + Number(i.line_total), 0),
  }))
}
