// Arma la carta de la noche a partir de la edición actual de la cena (la misma API pública que usa /magnolia).
// Los platos salen de lo cargado en Galia: si se corrige un nombre ahí, la carta se actualiza sola.

const capitalize = (text) => (text ? text.charAt(0).toUpperCase() + text.slice(1) : text)

// "Paté en pan brioche, peras caramelizadas y cebollas encurtidas" → título "Paté en pan brioche" y el resto como detalle.
// Si el plato ya tiene descripción cargada, se usa esa y el nombre queda entero.
export function splitDish(option) {
  const name = (option.name || '').trim()
  if (option.description) return { title: name, detail: option.description.trim() }
  const comma = name.indexOf(', ')
  if (comma < 8) return { title: name, detail: null }
  return { title: name.slice(0, comma), detail: capitalize(name.slice(comma + 2).trim()) }
}

const dishes = (event, course) => (event.options?.[course] || []).map((o) => ({ id: o.id, ...splitDish(o) }))

function section(slug, title, note, groups) {
  const kept = groups.filter((g) => g.items.length > 0)
  return kept.length ? { slug, title, note, groups: kept } : null
}

const has = (event, word) => (event.includes || []).some((i) => i.toLowerCase().includes(word))

export function drinks(event) {
  const items = []
  if (event.drink_description) items.push({ id: 'bebida', title: event.drink_description, detail: 'Incluida en el menú' })
  if (has(event, 'agua')) items.push({ id: 'agua', title: 'Agua', detail: 'Libre durante toda la noche' })
  if (has(event, 'café')) items.push({ id: 'cafe', title: 'Café', detail: 'Para cerrar la noche' })
  return items
}

export function cartaSections(event) {
  return [
    section('cortesia', 'Cortesía', 'De bienvenida', [{ title: null, items: dishes(event, 'cortesia') }]),
    section('entradas', 'Entradas', null, [{ title: null, items: dishes(event, 'entrada') }]),
    section('principales', 'Principales', null, [{ title: null, items: dishes(event, 'principal') }]),
    section('postres', 'Postres', null, [{ title: null, items: dishes(event, 'postre') }]),
    section('bebidas', 'Bebidas', null, [{ title: null, items: drinks(event) }]),
    section('vegetariano', 'Vegetariano', null, [{ title: null, items: dishes(event, 'vegetariano') }]),
    section('sin-tacc', 'Sin TACC', 'Preparados aparte, para quien lo pidió al reservar', [
      { title: 'Entrada', items: dishes(event, 'sin_tacc_entrada') },
      { title: 'Principal', items: dishes(event, 'sin_tacc') },
      { title: 'Postre', items: dishes(event, 'sin_tacc_postre') },
    ]),
    section('infantil', 'Menú infantil', null, [
      { title: 'Entrada', items: dishes(event, 'infantil_entrada') },
      { title: 'Principal', items: dishes(event, 'infantil') },
      { title: 'Postre', items: dishes(event, 'infantil_postre') },
    ]),
  ].filter(Boolean)
}

// Qué trae el menú completo, paso por paso, para el recuadro del precio.
export function menuSteps(event) {
  const opts = (course) => event.options?.[course] || []
  const steps = []
  if (opts('cortesia').length) steps.push({ title: 'Cortesía de bienvenida', detail: null })
  steps.push({ title: 'Entrada', detail: opts('entrada').length > 1 ? `A elegir entre ${opts('entrada').length}` : null })
  steps.push({ title: 'Plato principal', detail: opts('principal').length > 1 ? `A elegir entre ${opts('principal').length}` : null })
  if (event.drink_description || has(event, 'bebida')) steps.push({ title: 'Bebida', detail: event.drink_description || null })
  if (opts('postre').length || has(event, 'postre')) {
    steps.push({ title: 'Postre', detail: opts('postre').length > 1 ? `A elegir entre ${opts('postre').length}` : null })
  }
  if (has(event, 'café')) steps.push({ title: 'Café', detail: null })
  if (has(event, 'agua')) steps.push({ title: 'Agua libre', detail: null })
  return steps
}
