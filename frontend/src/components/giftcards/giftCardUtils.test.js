import { describe, expect, it } from 'vitest'
import { GIFT_STATUS_LABEL, printableCards, printableKey, suggestedAmount, totalsBreakdown } from './giftCardUtils'

const batch = {
  cards: [
    { id: 1, status: 'inactive' },
    { id: 2, status: 'active' },
    { id: 3, status: 'inactive' },
    { id: 4, status: 'voided' },
  ],
}

describe('printableCards', () => {
  it('imprime solo las tarjetas sin habilitar', () => {
    expect(printableCards(batch).map((c) => c.id)).toEqual([1, 3])
  })
  it('sin tanda no imprime nada', () => {
    expect(printableCards(undefined)).toEqual([])
  })
})

describe('printableKey', () => {
  it('cambia con las tarjetas y con el dorso', () => {
    expect(printableKey(batch, true)).toBe('1,3|back')
    expect(printableKey(batch, false)).toBe('1,3|front')
  })
  it('vacía si no hay nada para imprimir', () => {
    expect(printableKey({ cards: [{ id: 2, status: 'active' }] }, true)).toBe('')
  })
})

describe('suggestedAmount', () => {
  it('usa todo el saldo de la tarjeta si no alcanza', () => {
    expect(suggestedAmount(1000, 2700)).toBe(1000)
  })
  it('no pasa el saldo de la venta', () => {
    expect(suggestedAmount(5000, 2700)).toBe(2700)
  })
  it('nunca es negativo', () => {
    expect(suggestedAmount(-5, 100)).toBe(0)
  })
})

describe('GIFT_STATUS_LABEL', () => {
  it('nombra todos los estados', () => {
    expect(Object.keys(GIFT_STATUS_LABEL)).toEqual(['inactive', 'active', 'depleted', 'expired', 'voided'])
  })
})

describe('totalsBreakdown', () => {
  it('calcula el porcentaje canjeado y los saldos perdidos', () => {
    expect(totalsBreakdown({ loaded_total: 100000, redeemed_total: 40000, expired_balance: 0, voided_balance: 1500 }))
      .toEqual({ redeemedPct: 40, lost: [['saldo de tarjetas anuladas', 1500]] })
  })
  it('sin ventas no divide por cero', () => {
    expect(totalsBreakdown({ loaded_total: 0, redeemed_total: 0 })).toEqual({ redeemedPct: 0, lost: [] })
  })
})
