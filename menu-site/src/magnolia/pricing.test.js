import { describe, expect, it } from 'vitest'
import { estimate, money } from './pricing'

const event = { menu_price: 55000, pairing_price: 15000, deposit_percent: 50 }

describe('estimate', () => {
  it('suma menús y maridajes y calcula la seña del 50%', () => {
    expect(estimate(event, [{ pairing: true }, { pairing: false }])).toEqual({ total: 125000, deposit: 62500, pairings: 1 })
  })
  it('redondea la seña hacia arriba a peso entero', () => {
    expect(estimate({ ...event, menu_price: 55001 }, [{ pairing: false }]).deposit).toBe(27501)
  })
})

describe('money', () => {
  it('usa el formato de la marca: signo y sin punto de miles', () => {
    expect(money(62500)).toBe('$62500')
    expect(money(15000)).toBe('$15000')
  })
})
