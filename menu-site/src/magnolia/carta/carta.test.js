import { describe, expect, it } from 'vitest'
import { cartaSections, drinks, splitDish } from './carta'

describe('splitDish', () => {
  it('separa el plato en título y detalle en la primera coma', () => {
    expect(splitDish({ name: 'Paté en pan brioche, peras caramelizadas y cebollas encurtidas' }))
      .toEqual({ title: 'Paté en pan brioche', detail: 'Peras caramelizadas y cebollas encurtidas' })
  })
  it('deja el nombre entero si no tiene coma', () => {
    expect(splitDish({ name: 'Lingote de Chocotorta' })).toEqual({ title: 'Lingote de Chocotorta', detail: null })
  })
  it('usa la descripción cargada si la hay', () => {
    expect(splitDish({ name: 'Pavlova, con frutillas', description: 'Curd de limón' }))
      .toEqual({ title: 'Pavlova, con frutillas', detail: 'Curd de limón' })
  })
})

const event = {
  drink_description: 'Limonadas / gaseosas',
  includes: ['Bebida', 'Café', 'Agua libre'],
  options: {
    entrada: [{ id: 1, name: 'Tostón en pan de campo, ricota montada' }],
    principal: [{ id: 2, name: 'Agnolotti del plin' }],
    postre: [],
    cortesia: [],
    vegetariano: [],
    sin_tacc: [{ id: 3, name: 'Canelones de verdura' }],
    sin_tacc_entrada: [],
    sin_tacc_postre: [],
    infantil: [], infantil_entrada: [], infantil_postre: [],
  },
}

describe('cartaSections', () => {
  it('arma solo las secciones que tienen platos', () => {
    expect(cartaSections(event).map((s) => s.slug)).toEqual(['entradas', 'principales', 'bebidas', 'sin-tacc'])
  })
  it('en sin TACC deja solo los pasos cargados', () => {
    const sinTacc = cartaSections(event).find((s) => s.slug === 'sin-tacc')
    expect(sinTacc.groups.map((g) => g.title)).toEqual(['Principal'])
  })
})

describe('drinks', () => {
  it('suma la bebida incluida, el agua libre y el café', () => {
    expect(drinks(event).map((d) => d.title)).toEqual(['Limonadas / gaseosas', 'Agua', 'Café'])
  })
})
