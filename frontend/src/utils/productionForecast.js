// Utilidades del reporte de Producción (pronóstico por turno).

const normalize = (text) =>
  (text || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

// Agrupa por categoría manteniendo el orden del backend; filtra por nombre (sin tildes ni mayúsculas).
export const groupByCategory = (products, query) => {
  const needle = normalize(query).trim()
  const groups = []
  const byCategory = new Map()
  for (const product of products || []) {
    if (needle && !normalize(`${product.producto} ${product.variante || ''}`).includes(needle)) continue
    if (!byCategory.has(product.categoria)) {
      const group = { categoria: product.categoria, products: [] }
      byCategory.set(product.categoria, group)
      groups.push(group)
    }
    byCategory.get(product.categoria).products.push(product)
  }
  return groups
}

export const formatUnits = (value) =>
  new Intl.NumberFormat('es-AR', { maximumFractionDigits: 1 }).format(value || 0)

// Nombres de variante que no agregan nada: la única variante de un producto, o la que repite su nombre.
const GENERIC_VARIANTS = new Set(['unidad', 'unico', 'unica', 'default', 'estandar'])

export const productName = (product) => {
  const variant = normalize(product.variante).trim()
  if (!variant || GENERIC_VARIANTS.has(variant) || variant === normalize(product.producto).trim()) {
    return product.producto
  }
  return `${product.producto} (${product.variante})`
}

// 'YYYY-MM-DD' + n días, en aritmética local (new Date('YYYY-MM-DD') es UTC y en Argentina corre un día).
export const addDays = (iso, days) => {
  const [year, month, day] = iso.split('-').map(Number)
  const date = new Date(year, month - 1, day + days)
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

const WEEKDAYS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb']

// 'YYYY-MM-DD' → 'sáb 7/11'
export const shortDay = (iso) => {
  const [year, month, day] = iso.split('-').map(Number)
  return `${WEEKDAYS[new Date(year, month - 1, day).getDay()]} ${day}/${month}`
}

// Envuelve un pedido async: cada resultado viene marcado `stale` si después se lanzó otro pedido,
// para que una respuesta lenta de un día anterior no pise la del día elegido.
export const latestOnly = (fn) => {
  let latest = 0
  return async (...args) => {
    const id = ++latest
    const value = await fn(...args)
    return { stale: id !== latest, value }
  }
}

// Mañana en hora Argentina, como 'YYYY-MM-DD'.
export const tomorrowArgentina = () => {
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Argentina/Buenos_Aires' }).format(new Date())
  return addDays(today, 1)
}
