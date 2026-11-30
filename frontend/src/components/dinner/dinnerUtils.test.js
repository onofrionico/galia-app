import { describe, expect, it } from 'vitest'
import { STATUS_LABEL, guestNotes, statusLabel } from './dinnerUtils'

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
