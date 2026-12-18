import { describe, expect, it } from 'vitest'
import {
  allDay, clockOffset, countByStatus, elapsedSeconds, formatElapsed, isWatchOnly, newReadyKeys, newTicketIds,
  readStation, readyForWaiter, splitBoard, ticketTone, writeStation,
} from './kitchen'

const memory = () => {
  const values = new Map()
  return { getItem: (k) => values.get(k) ?? null, setItem: (k, v) => values.set(k, v), removeItem: (k) => values.delete(k) }
}

describe('estación guardada', () => {
  it('guarda y lee el id', () => {
    const storage = memory()
    expect(readStation(storage)).toBeNull()
    writeStation(3, storage)
    expect(readStation(storage)).toBe(3)
    writeStation(null, storage)
    expect(readStation(storage)).toBeNull()
  })
})

describe('tiempos', () => {
  it('usa el reloj del servidor', () => {
    const now = Date.parse('2026-12-17T12:00:00Z')
    const offset = clockOffset('2026-12-17T12:00:30', now)
    expect(offset).toBe(30000)
    expect(elapsedSeconds('2026-12-17T11:58:00', now, offset)).toBe(150)
  })

  it('formatea minutos y horas', () => {
    expect(formatElapsed(65)).toBe('1:05')
    expect(formatElapsed(3720)).toBe('1 h 02')
  })

  it('colorea según los umbrales de la estación', () => {
    const station = { warn_after_minutes: 5, late_after_minutes: 10 }
    expect(ticketTone(299, station)).toBe('ok')
    expect(ticketTone(300, station)).toBe('warn')
    expect(ticketTone(600, station)).toBe('late')
  })
})

describe('tablero', () => {
  const tickets = [
    { id: 1, status: 'new', items: [{ text: 'Tostado', modifiers: [], quantity: '2', state: 'new' }] },
    { id: 2, status: 'in_progress', items: [
      { text: 'Tostado', modifiers: [], quantity: '1', state: 'in_progress' },
      { text: 'Tostado', modifiers: ['Sin TACC'], quantity: '1', state: 'ready' },
    ] },
    { id: 3, status: 'ready', items: [{ text: 'Tostado', modifiers: [], quantity: '5', state: 'ready' }] },
    { id: 4, status: 'ready', alert: 'note', items: [] },
  ]

  it('separa lo listo', () => {
    const { active, ready } = splitBoard(tickets)
    expect(active.map((t) => t.id)).toEqual([1, 2, 4])
    expect(ready.map((t) => t.id)).toEqual([3])
    expect(countByStatus(tickets)).toEqual({ new: 1, inProgress: 1, ready: 2 })
  })

  it('suma lo pendiente para todo el día', () => {
    expect(allDay(tickets)).toEqual([{ text: 'Tostado', quantity: 3 }])
  })

  it('detecta comandas nuevas después de la primera consulta', () => {
    expect(newTicketIds(null, tickets)).toEqual([])
    expect(newTicketIds(new Set([2]), tickets)).toEqual([1])
  })
})

describe('para retirar', () => {
  const tickets = [{ id: 1, sale: { id: 10, waiter_id: 7 } }, { id: 2, sale: { id: 11, waiter_id: 8 } }]

  it('filtra por mozo', () => {
    expect(readyForWaiter(tickets, 7).map((t) => t.id)).toEqual([1])
    expect(readyForWaiter(tickets, 7, true)).toHaveLength(2)
  })

  it('avisa solo lo nuevo', () => {
    const first = newReadyKeys(null, tickets)
    expect(first.fresh).toEqual([])
    const next = newReadyKeys(new Set(['1:10']), tickets)
    expect(next.fresh).toEqual(['2:11'])
  })
})

describe('modo solo mirar', () => {
  it('se activa con ?solo_mirar=1 y no por defecto', () => {
    expect(isWatchOnly(new URLSearchParams('solo_mirar=1'))).toBe(true)
    expect(isWatchOnly(new URLSearchParams('solo_mirar=Sí'))).toBe(true)
    expect(isWatchOnly(new URLSearchParams(''))).toBe(false)
    expect(isWatchOnly(new URLSearchParams('solo_mirar=0'))).toBe(false)
  })
})
