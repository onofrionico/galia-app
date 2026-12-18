import { parseServerDate } from '@/pos/utils/time'

// Lógica de la pantalla de cocina, sin React (se prueba en kitchen.test.js).

const STATION_KEY = 'galia.kitchen.station'

export function readStation(storage = globalThis.localStorage) {
  const value = Number(storage?.getItem(STATION_KEY))
  return Number.isInteger(value) && value > 0 ? value : null
}

// Modo "solo mirar": /cocina?solo_mirar=1 (también acepta true, si o sí).
export function isWatchOnly(searchParams) {
  const value = (searchParams?.get?.('solo_mirar') ?? '').toLowerCase()
  return ['1', 'true', 'si', 'sí'].includes(value)
}

export function writeStation(id, storage = globalThis.localStorage) {
  if (id) storage?.setItem(STATION_KEY, String(id))
  else storage?.removeItem(STATION_KEY)
}

// Diferencia entre el reloj del servidor y el de la tablet, para que el tiempo transcurrido no dependa de la
// hora de la tablet.
export function clockOffset(serverTime, nowMs = Date.now()) {
  const server = parseServerDate(serverTime)
  return server ? server.getTime() - nowMs : 0
}

export function elapsedSeconds(iso, nowMs, offset = 0) {
  const date = parseServerDate(iso)
  if (!date) return 0
  return Math.max(0, Math.floor((nowMs + offset - date.getTime()) / 1000))
}

export function formatElapsed(seconds) {
  const minutes = Math.floor(seconds / 60)
  const rest = String(seconds % 60).padStart(2, '0')
  if (minutes < 60) return `${minutes}:${rest}`
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')}`
}

// Color de la tarjeta según lo que lleva desde que entró, con los umbrales de la estación.
export function ticketTone(seconds, station) {
  const warn = (station?.warn_after_minutes ?? 8) * 60
  const late = (station?.late_after_minutes ?? 15) * 60
  if (seconds >= late) return 'late'
  if (seconds >= warn) return 'warn'
  return 'ok'
}

// Las tarjetas en curso (nuevas, en preparación y las que tienen un aviso sin ver) van al tablero; las listas
// van a la franja de "Listas para retirar".
export function splitBoard(tickets = []) {
  const ready = tickets.filter((t) => t.status === 'ready' && !t.alert)
  const active = tickets.filter((t) => !(t.status === 'ready' && !t.alert))
  return { active, ready }
}

export function countByStatus(tickets = []) {
  return {
    new: tickets.filter((t) => t.status === 'new').length,
    inProgress: tickets.filter((t) => t.status === 'in_progress').length,
    ready: tickets.filter((t) => t.status === 'ready').length,
  }
}

const itemKey = (item) => [item.text, ...(item.modifiers ?? [])].join(' · ')

// "Todo el día": lo pendiente sumado por producto, variante y modificadores (las notas no se suman).
export function allDay(tickets = []) {
  const totals = new Map()
  for (const ticket of tickets) {
    for (const item of ticket.items ?? []) {
      if (!['new', 'in_progress'].includes(item.state)) continue
      const key = itemKey(item)
      totals.set(key, (totals.get(key) ?? 0) + Number(item.quantity))
    }
  }
  return [...totals.entries()]
    .map(([text, quantity]) => ({ text, quantity }))
    .sort((a, b) => b.quantity - a.quantity || a.text.localeCompare(b.text))
}

// Comandas que no estaban en la consulta anterior (para el sonido). En la primera consulta no suena nada.
export function newTicketIds(previousIds, tickets = []) {
  if (previousIds == null) return []
  return tickets.filter((t) => t.status === 'new' && !previousIds.has(t.id)).map((t) => t.id)
}

// Lo listo para retirar que le toca a este mozo (o todo, si es caja).
export function readyForWaiter(tickets = [], userId, all = false) {
  return all ? tickets : tickets.filter((t) => t.sale?.waiter_id === userId)
}

// Comandas listas que no estaban en la consulta anterior (para avisar al mozo).
export function newReadyKeys(previousKeys, tickets = []) {
  const keys = tickets.map((t) => `${t.id}:${t.sale?.id}`)
  if (previousKeys == null) return { keys: new Set(keys), fresh: [] }
  return { keys: new Set(keys), fresh: keys.filter((k) => !previousKeys.has(k)) }
}
