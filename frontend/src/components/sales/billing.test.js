import { describe, expect, it, vi } from 'vitest'
import { canInvoice, invoiceSalesInBulk } from './billing'

const sale = (id, status = 'not_invoiced', extra = {}) =>
  ({ id: id * 10, pos_sale_id: id, estado: 'Cerrada', factura: { status }, ...extra })

const authorized = (label) => ({ status: 'authorized', label })

describe('canInvoice', () => {
  it('solo ventas del POS cerradas con algo por facturar', () => {
    expect(canInvoice(sale(1))).toBe(true)
    expect(canInvoice(sale(1, 'partial'))).toBe(true)
    expect(canInvoice(sale(1, 'invoiced'))).toBe(false)
    expect(canInvoice(sale(1, 'external'))).toBe(false)
    expect(canInvoice(sale(1, 'pending'))).toBe(false)
    expect(canInvoice(sale(1, 'not_invoiced', { estado: 'Cancelada' }))).toBe(false)
    expect(canInvoice({ id: 5, estado: 'Cerrada', pos_sale_id: null, factura: null })).toBe(false)
  })
})

describe('invoiceSalesInBulk', () => {
  it('factura cada grupo como consumidor final sin imprimir y sigue aunque una venta falle', async () => {
    const api = {
      preview: vi.fn(async (id) => ({ groups: id === 2 ? [{ emitter_id: 1 }, { emitter_id: 2 }] : [{ emitter_id: 1 }] })),
      issue: vi.fn(async (id, customer, emitterId) => {
        if (id === 3) throw { response: { status: 400, data: { error: 'Para facturas desde $ 100.000 hay que identificar al cliente' } } }
        return authorized(`Factura C ${id}-${emitterId}`)
      }),
    }
    const progress = vi.fn()
    const results = await invoiceSalesInBulk([sale(1), sale(2), sale(3), sale(4)], api, progress)
    expect(api.issue).toHaveBeenCalledWith(1, null, 1, { print: false })
    expect(results.map((r) => [r.ok, r.labels])).toEqual([
      [true, ['Factura C 1-1']], [true, ['Factura C 2-1', 'Factura C 2-2']], [false, []], [true, ['Factura C 4-1']],
    ])
    expect(results[2].error).toContain('identificar al cliente')
    expect(progress).toHaveBeenLastCalledWith(4, 4)
  })

  it('se corta si una factura queda sin confirmar', async () => {
    const api = {
      preview: vi.fn(async () => ({ groups: [{ emitter_id: 1 }] })),
      issue: vi.fn(async (id) => (id === 1 ? { status: 'pending', label: 'Factura C 1' } : authorized('x'))),
    }
    const results = await invoiceSalesInBulk([sale(1), sale(2)], api)
    expect(results[0]).toMatchObject({ ok: false, error: expect.stringContaining('sin confirmar') })
    expect(results[1]).toMatchObject({ ok: false, skipped: true })
    expect(api.issue).toHaveBeenCalledTimes(1)
  })

  it('avisa cuando ya no queda nada por facturar', async () => {
    const api = { preview: vi.fn(async () => ({ groups: [] })), issue: vi.fn() }
    const [result] = await invoiceSalesInBulk([sale(1)], api)
    expect(result).toMatchObject({ ok: false, error: 'No queda nada para facturar' })
  })
})
