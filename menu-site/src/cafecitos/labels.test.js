import { describe, expect, it } from 'vitest'
import { availableNow, nextGoal, profileBody, reachable, scheduleNote, stamps } from './labels'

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

describe('nextGoal', () => {
  it('elige el premio más barato que todavía no alcanza', () => {
    expect(nextGoal(9, [torta, cafe, focaccia])).toEqual({ reward: focaccia, missing: 1 })
  })
  it('si alcanza para todo no hay próximo', () => {
    expect(nextGoal(20, [cafe, torta])).toBeNull()
  })
})

describe('stamps', () => {
  it('un sello por cafecito hasta 20', () => {
    expect(stamps(12, 15)).toEqual({ total: 15, filled: 12 })
  })
  it('premios caros llenan 10 sellos en proporción', () => {
    expect(stamps(12, 40)).toEqual({ total: 10, filled: 3 })
  })
  it('sin premio no hay sellos', () => {
    expect(stamps(5, 0)).toEqual({ total: 0, filled: 0 })
  })
})

describe('availableNow', () => {
  it('solo un false explícito lo marca como no disponible', () => {
    expect(availableNow({ available_now: false })).toBe(false)
    expect(availableNow({ available_now: true })).toBe(true)
    expect(availableNow({})).toBe(true)
  })
})
