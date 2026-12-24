import { describe, expect, it } from 'vitest'
import { lockedReason, targetMethods } from './paymentMethodChange'

const methods = [
  { id: 1, name: 'Efectivo', is_active: true },
  { id: 5, name: 'MercadoPago', is_active: true },
  { id: 3, name: 'Crédito', is_active: false },
  { id: 9, name: 'Gift card', is_active: true, is_gift_card: true },
]
const payment = (extra = {}) => ({ id: 10, payment_method_id: 5, is_active: true, mp_payment_id: null, ...extra })

describe('lockedReason', () => {
  it('deja cambiar un pago activo cargado a mano', () => {
    expect(lockedReason(payment(), methods)).toBeNull()
  })
  it('no deja cambiar anulados, gift cards ni cobros reales de Mercado Pago', () => {
    expect(lockedReason(payment({ is_active: false }), methods)).toBe('Anulado')
    expect(lockedReason(payment({ payment_method_id: 9 }), methods)).toBe('Gift card')
    expect(lockedReason(payment({ mp_payment_id: 'abc' }), methods)).toBe('Cobro de Mercado Pago')
  })
})

describe('targetMethods', () => {
  it('ofrece los medios activos, sin Gift card ni el actual', () => {
    expect(targetMethods(payment(), methods).map((m) => m.name)).toEqual(['Efectivo'])
  })
})
