import { describe, expect, it } from 'vitest'
import { EMPTY_SCHEDULE, scheduleBody, scheduleFrom, scheduleSummary } from './rewardSchedule'

describe('scheduleBody', () => {
  it('arma el ejemplo de las focaccias', () => {
    expect(scheduleBody({ weekdays: [4, 1, 3, 2], available_from: '13:00', available_until: '16:00',
      starts_on: '2026-12-23', ends_on: '2027-03-01' })).toEqual({
      weekdays: [1, 2, 3, 4], available_from: '13:00', available_until: '16:00',
      starts_on: '2026-12-23', ends_on: '2027-03-01' })
  })

  it('lo vacío va como null', () => {
    expect(scheduleBody(EMPTY_SCHEDULE)).toEqual({
      weekdays: [], available_from: null, available_until: null, starts_on: null, ends_on: null })
  })
})

describe('scheduleFrom', () => {
  it('pasa los null a texto vacío', () => {
    expect(scheduleFrom({ weekdays: [], available_from: null, available_until: null, starts_on: null, ends_on: null }))
      .toEqual(EMPTY_SCHEDULE)
  })
})

describe('scheduleSummary', () => {
  it('muestra siempre, el horario o que terminó', () => {
    expect(scheduleSummary({ schedule: null })).toBe('Siempre')
    expect(scheduleSummary({ schedule: 'lun a jue · de 13 a 16 h' })).toBe('lun a jue · de 13 a 16 h')
    expect(scheduleSummary({ schedule: 'hasta 1/3/2027', ended: true })).toBe('Terminó (hasta 1/3/2027)')
  })
})
