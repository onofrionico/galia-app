import { describe, expect, it } from 'vitest'
import { categoriesOf, rewardSummary, toggleId } from './rewardItems'

describe('categoriesOf', () => {
  it('lista las categorías sin repetir, ordenadas', () => {
    const variants = [
      { id: 1, category_id: 2, category_name: 'Panadería' },
      { id: 2, category_id: 1, category_name: 'Cafetería' },
      { id: 3, category_id: 2, category_name: 'Panadería' },
    ]
    expect(categoriesOf(variants)).toEqual([{ id: 1, name: 'Cafetería' }, { id: 2, name: 'Panadería' }])
  })
})

describe('toggleId', () => {
  it('agrega y saca', () => {
    expect(toggleId([1, 2], 3)).toEqual([1, 2, 3])
    expect(toggleId([1, 2], 1)).toEqual([2])
  })
})

describe('rewardSummary', () => {
  it('muestra categorías y productos', () => {
    expect(rewardSummary({
      categories: [{ id: 1, name: 'Cafetería' }],
      variants: [{ id: 5, product_name: 'Medialuna', variant_name: 'Unidad' }],
    })).toBe('Cafetería (toda la categoría), Medialuna · Unidad')
    expect(rewardSummary({ categories: [], variants: [] })).toBe('—')
  })
})
