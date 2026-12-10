import { describe, expect, it } from 'vitest'
import { groupVariantsByProduct } from './loyaltyVariants'

const variants = [
  { id: 1, product_id: 10, product_name: 'Cortado', category_id: 1, variant_name: 'Chico' },
  { id: 2, product_id: 10, product_name: 'Cortado', category_id: 1, variant_name: 'Grande' },
  { id: 3, product_id: 20, product_name: 'Medialuna', category_id: 2, variant_name: 'Unidad' },
]

describe('groupVariantsByProduct', () => {
  it('sin categoría agrupa todo por producto', () => {
    const products = groupVariantsByProduct(variants)
    expect(products.map((p) => [p.name, p.variants.length])).toEqual([['Cortado', 2], ['Medialuna', 1]])
  })

  it('con categoría muestra toda la categoría sin necesidad de buscar', () => {
    expect(groupVariantsByProduct(variants, '1').map((p) => p.name)).toEqual(['Cortado'])
    expect(groupVariantsByProduct(variants, '2').map((p) => p.name)).toEqual(['Medialuna'])
  })
})
