// Ayudas para armar lo que entrega un premio: categorías enteras y/o productos sueltos.

export function categoriesOf(variants) {
  const byId = new Map()
  for (const v of variants ?? []) {
    if (v.category_id && !byId.has(v.category_id)) byId.set(v.category_id, { id: v.category_id, name: v.category_name })
  }
  return [...byId.values()].sort((a, b) => (a.name ?? '').localeCompare(b.name ?? '', 'es'))
}

export function toggleId(ids, id) {
  return ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]
}

// "Cafetería (toda la categoría), Medialuna · Unidad"
export function rewardSummary(reward) {
  const categories = (reward.categories ?? []).map((c) => `${c.name} (toda la categoría)`)
  const variants = (reward.variants ?? []).map((v) => `${v.product_name} · ${v.variant_name}`)
  return [...categories, ...variants].join(', ') || '—'
}
