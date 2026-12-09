import { describe, expect, it } from 'vitest'
import { footerChips, groupTicketItems, itemButtons } from './saleLayout'

describe('footerChips', () => {
  it('con todo habilitado devuelve las 6 acciones en orden y solo anular es peligrosa', () => {
    const all = { discount: true, printBill: true, move: true, split: true, close: true, cancelSale: true }
    const chips = footerChips(all)
    expect(chips.map((c) => c.key)).toEqual(['discount', 'printBill', 'move', 'split', 'close', 'cancelSale'])
    expect(chips.map((c) => c.label)).toEqual([
      'Descuento', 'Precuenta', 'Mover de mesa', 'Dividir la cuenta', 'Cerrar con saldo 0', 'Anular la venta',
    ])
    expect(chips.filter((c) => c.danger).map((c) => c.key)).toEqual(['cancelSale'])
  })

  it('sin acciones habilitadas devuelve una lista vacía', () => {
    expect(footerChips({})).toEqual([])
  })

  it('omite las deshabilitadas', () => {
    expect(footerChips({ cancelSale: false, split: true }).map((c) => c.key)).toEqual(['split'])
  })
})

describe('itemButtons', () => {
  it('ítem pendiente: solo borrar', () => {
    expect(itemButtons({ remove: true }).map((b) => b.key)).toEqual(['remove'])
  })

  it('ítem confirmado: descuento y anular, en ese orden', () => {
    const buttons = itemButtons({ discount: true, cancel: true })
    expect(buttons.map((b) => b.key)).toEqual(['discount', 'cancel'])
    expect(buttons.map((b) => b.label)).toEqual(['Descuento al ítem', 'Anular'])
    expect(buttons.map((b) => b.danger)).toEqual([false, true])
  })

  it('sin acciones devuelve una lista vacía', () => {
    expect(itemButtons({})).toEqual([])
  })
})

describe('groupTicketItems', () => {
  const item = (id, extra = {}) => ({
    id, product_variant_id: 1, modifiers: [], unit_price: 1000, modifiers_total: 0, note: null,
    quantity: 1, line_total: 1000, status: 'confirmed', batch: 1, ...extra,
  })

  it('junta el mismo producto de tandas distintas', () => {
    const groups = groupTicketItems([item(1, { quantity: 2, line_total: 2000 }), item(2, { batch: 2 })])
    expect(groups).toHaveLength(1)
    expect(groups[0]).toMatchObject({ quantity: 3, lineTotal: 3000 })
    expect(groups[0].items.map((i) => i.id)).toEqual([1, 2])
  })

  it('separa por nota, modificadores, variante y anulados', () => {
    const groups = groupTicketItems([
      item(1), item(2, { note: 'tibio' }), item(3, { modifiers: [{ option_id: 5 }] }),
      item(4, { product_variant_id: 2 }), item(5, { status: 'cancelled' }), item(6, { batch: 3 }),
    ])
    expect(groups.map((g) => g.items.map((i) => i.id))).toEqual([[1, 6], [2], [3], [4], [5]])
  })
})
