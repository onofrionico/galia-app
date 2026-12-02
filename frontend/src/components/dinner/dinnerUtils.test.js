import { describe, expect, it } from 'vitest'
import { STATUS_LABEL, guestNotes, statusLabel, editionLabel } from './dinnerUtils'

describe('dinnerUtils', () => {
  it('nombra cada estado de reserva', () => {
    expect(statusLabel('pagada_sin_lugar')).toBe('Pagada sin lugar')
    expect(statusLabel('confirmada')).toBe('Confirmada')
    expect(Object.keys(STATUS_LABEL)).toEqual(['pendiente', 'confirmada', 'vencida', 'cancelada', 'pagada_sin_lugar'])
  })

  it('resume las notas de un comensal', () => {
    expect(guestNotes({ pairing: true, gluten_free: true, vegetarian: false, allergies: 'nueces' }))
      .toBe('Maridaje · Sin TACC · Alergias: nueces')
    expect(guestNotes({ pairing: false, gluten_free: false, vegetarian: false, allergies: null })).toBe('')
  })
})

describe('editionLabel', () => {
  it('muestra día corto, fecha y si es la actual', () => {
    expect(editionLabel({ event_date: '2026-12-11', is_current: true })).toBe('vie 11/12 · actual')
    expect(editionLabel({ event_date: '2027-01-05', is_current: false })).toBe('mar 05/01')
  })
})
