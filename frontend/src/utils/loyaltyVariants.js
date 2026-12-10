// Agrupa las variantes por producto y, si hay categoría elegida, deja solo las de esa categoría.
export function groupVariantsByProduct(variants, categoryId = '') {
  const map = new Map()
  variants
    .filter((v) => !categoryId || String(v.category_id) === String(categoryId))
    .forEach((v) => {
      if (!map.has(v.product_id)) map.set(v.product_id, { id: v.product_id, name: v.product_name, variants: [] })
      map.get(v.product_id).variants.push(v)
    })
  return [...map.values()]
}
