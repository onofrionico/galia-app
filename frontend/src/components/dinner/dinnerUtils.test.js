import { describe, expect, it } from 'vitest'
import { STATUS_LABEL, emptyGuest, estimateDeposit, estimateTotal, guestCourses, guestNotes, resizeGuests, statusLabel, editionLabel, toManualPayload, whatsappUrl } from './dinnerUtils'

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

describe('reserva cargada a mano', () => {
  const options = { entrada: [{ id: 1 }], principal: [{ id: 2 }], sin_tacc: [{ id: 3 }], infantil: [{ id: 4 }] }
  const event = { menu_price: 55000, pairing_price: 15000, kids_menu_price: 20000, deposit_percent: 50 }

  it('elige los cursos según el menú del comensal', () => {
    expect(guestCourses(options, emptyGuest())).toEqual({ starter: 'entrada', main: 'principal', dessert: null })
    expect(guestCourses(options, { ...emptyGuest(), gluten_free: true })).toEqual({ starter: 'entrada', main: 'sin_tacc', dessert: null })
    expect(guestCourses(options, { ...emptyGuest(), is_child: true })).toEqual({ starter: null, main: 'infantil', dessert: null })
  })

  it('estima total y seña como el backend', () => {
    const guests = [{ ...emptyGuest(), pairing: true }, emptyGuest(), { ...emptyGuest(), is_child: true }]
    expect(estimateTotal(event, guests)).toBe(145000)
    expect(estimateDeposit(event, 125001)).toBe(62501)
  })

  it('arma el payload con ids numéricos y sin los cursos que no corresponden', () => {
    const state = { name: ' Laura ', phone: '11 4444 5555', email: '', notes: '', slotId: '7', depositMode: 'none', holdHours: 24,
      guests: [{ ...emptyGuest(), is_child: true, starter_option_id: '1', main_option_id: '4', pairing: true }] }
    const payload = toManualPayload(state, options)
    expect(payload).toMatchObject({ name: 'Laura', email: null, slot_id: 7, deposit_mode: 'none' })
    expect(payload.hold_hours).toBeUndefined()
    expect(payload.guests[0]).toMatchObject({ starter_option_id: null, main_option_id: 4, pairing: false, allergies: null })
    expect(resizeGuests(payload.guests, 3)).toHaveLength(3)
  })

  it('arma el link de WhatsApp con el número internacional', () => {
    expect(whatsappUrl('011 4444-5555', 'hola')).toBe('https://wa.me/5491144445555?text=hola')
    expect(whatsappUrl('+54 9 221 444 5555', 'a b')).toBe('https://wa.me/5492214445555?text=a%20b')
    expect(whatsappUrl('4444-5555', 'hola')).toBeNull()
  })
})
