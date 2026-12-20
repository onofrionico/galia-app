import { describe, expect, it } from 'vitest'
import { cafecitosPromoEnabled, markCafecitosPromoSeen, shouldShowCafecitosPromo } from './cafecitosPromo'

function memoryStorage(initial = {}) {
  const store = { ...initial }
  return {
    store,
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v) },
    removeItem: (k) => { delete store[k] },
  }
}

const broken = {
  getItem: () => { throw new Error('bloqueado') },
  setItem: () => { throw new Error('bloqueado') },
}

describe('aviso de Mis cafecitos en la carta', () => {
  it('sale la primera vez', () => {
    expect(shouldShowCafecitosPromo(memoryStorage())).toBe(true)
  })

  it('no vuelve a salir después de cerrarlo o ir a registrarse', () => {
    const storage = memoryStorage()
    markCafecitosPromoSeen(storage)
    expect(shouldShowCafecitosPromo(storage)).toBe(false)
  })

  it('no sale si ya tiene sesión de Mis cafecitos', () => {
    expect(shouldShowCafecitosPromo(memoryStorage({ 'galia.cafecitos.token': 'abc' }))).toBe(false)
  })

  it('sale y no rompe si localStorage tira error', () => {
    expect(shouldShowCafecitosPromo(broken)).toBe(true)
    expect(() => markCafecitosPromoSeen(broken)).not.toThrow()
  })

  it('sale y no rompe si no hay localStorage', () => {
    expect(shouldShowCafecitosPromo(null)).toBe(true)
    expect(() => markCafecitosPromoSeen(null)).not.toThrow()
  })
})

describe('interruptor del aviso en la configuración de la carta', () => {
  it('está prendido si la carta lo trae prendido o no lo trae', () => {
    expect(cafecitosPromoEnabled({ cafecitos_promo: true })).toBe(true)
    expect(cafecitosPromoEnabled({})).toBe(true)
    expect(cafecitosPromoEnabled(undefined)).toBe(true)
  })

  it('está apagado si lo apagaron desde la app', () => {
    expect(cafecitosPromoEnabled({ cafecitos_promo: false })).toBe(false)
  })
})
