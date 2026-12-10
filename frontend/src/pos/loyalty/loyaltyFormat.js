export function customerChip(customer, preview = 0) {
  const base = `${customer.full_name} · ${customer.balance ?? 0} ☕`
  return preview > 0 ? `${base} · +${preview}` : base
}

export function missingFor(balance, cost) {
  return Math.max(0, cost - (balance ?? 0))
}

// Productos que puede entregar un premio, en el orden del catálogo del POS: [{ product, variant }].
export function rewardOptions(products, variantIds) {
  const ids = new Set(variantIds ?? [])
  return (products ?? []).flatMap((product) => product.variants
    .filter((variant) => ids.has(variant.id))
    .map((variant) => ({ product, variant })))
}

export function optionLabel({ product, variant }) {
  return product.variants.length > 1 ? `${product.name} · ${variant.name}` : product.name
}
