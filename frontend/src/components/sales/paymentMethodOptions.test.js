import { describe, expect, it } from 'vitest'
import { paymentMethodOptions } from './paymentMethodOptions'

const methods = ['Efectivo', 'Débito', 'MercadoPago', 'Mixto']

describe('paymentMethodOptions', () => {
  it('lista los medios del POS con Mixto explicado', () => {
    expect(paymentMethodOptions(methods)).toEqual([
      { value: 'Efectivo', label: 'Efectivo' },
      { value: 'Débito', label: 'Débito' },
      { value: 'MercadoPago', label: 'MercadoPago' },
      { value: 'Mixto', label: 'Mixto (varios medios)' },
    ])
  })

  it('suma el valor que ya tenía la venta si no está en la lista', () => {
    const options = paymentMethodOptions(methods, 'Getnetsantander')
    expect(options).toHaveLength(5)
    expect(options.at(-1)).toEqual({ value: 'Getnetsantander', label: 'Getnetsantander (cargado antes)' })
  })

  it('no repite un valor que ya está en la lista ni agrega uno vacío', () => {
    expect(paymentMethodOptions(methods, 'Efectivo')).toHaveLength(4)
    expect(paymentMethodOptions(methods, '')).toHaveLength(4)
    expect(paymentMethodOptions(undefined, null)).toEqual([])
  })
})
