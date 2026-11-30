import { describe, expect, it } from 'vitest'
import { destinationLabel, syncLabel } from './fudoSummary'

describe('syncLabel', () => {
  it('sin sincronizar', () => {
    expect(syncLabel(null)).toBe('Fudo sin actualizar')
  })
  it('muestra la hora de Argentina aunque en UTC sea otro día', () => {
    expect(syncLabel('2026-11-29T02:30:00')).toBe('Fudo actualizado a las 23:30')
  })
})

describe('destinationLabel', () => {
  it('medio de Galia al que se suma', () => {
    expect(destinationLabel({ payment_method_name: 'Efectivo' })).toBe('→ Efectivo')
  })
  it('informativo cuando no está mapeado', () => {
    expect(destinationLabel({ payment_method_name: null })).toBe('Solo informativo')
  })
})
