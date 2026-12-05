import { describe, expect, it } from 'vitest'
import { argentinaWeek } from './argentinaWeek'

describe('argentinaWeek', () => {
  it('devuelve lunes a domingo de la semana actual', () => {
    // Viernes 4/12/2026 al mediodía de Argentina
    expect(argentinaWeek(0, new Date('2026-12-04T15:00:00Z'))).toEqual({ start: '2026-11-30', end: '2026-12-06' })
  })

  it('devuelve la semana siguiente', () => {
    expect(argentinaWeek(1, new Date('2026-12-04T15:00:00Z'))).toEqual({ start: '2026-12-07', end: '2026-12-13' })
  })

  it('el domingo sigue perteneciendo a la semana que empezó el lunes', () => {
    expect(argentinaWeek(0, new Date('2026-12-06T20:00:00Z'))).toEqual({ start: '2026-11-30', end: '2026-12-06' })
  })

  it('usa la hora argentina: lunes 01:30 UTC todavía es domingo en Argentina', () => {
    expect(argentinaWeek(0, new Date('2026-12-07T01:30:00Z'))).toEqual({ start: '2026-11-30', end: '2026-12-06' })
  })
})
