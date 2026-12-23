import { describe, expect, it } from 'vitest'
import { profileBody, reachable, scheduleNote } from './labels'

const cafe = { name: 'Café', cost: 8 }
const focaccia = { name: 'Focaccia', cost: 10 }
const torta = { name: 'Torta', cost: 16 }

describe('reachable', () => {
  it('separa lo que alcanza de lo que falta', () => {
    expect(reachable(14, [cafe, focaccia, torta])).toEqual({
      available: [cafe, focaccia],
      next: [{ reward: torta, missing: 2 }],
    })
  })
  it('sin saldo nada alcanza', () => {
    expect(reachable(0, [cafe]).available).toEqual([])
  })
})

describe('profileBody', () => {
  it('manda solo lo que se completó', () => {
    expect(profileBody({ phone: ' 2323 ', birthDate: '', referral: 'instagram' }))
      .toEqual({ phone: '2323', referral_source: 'instagram' })
  })
  it('vacío no manda nada', () => {
    expect(profileBody({})).toEqual({})
  })
})

describe('scheduleNote', () => {
  it('muestra cuándo se canjea un premio con horario', () => {
    expect(scheduleNote({ name: 'Focaccia', cost: 4, schedule: 'lun a jue · de 13 a 16 h · hasta 1/3/2027' }))
      .toBe('Solo lun a jue · de 13 a 16 h · hasta 1/3/2027')
    expect(scheduleNote({ name: 'Café', cost: 8, schedule: null })).toBeNull()
  })
})
