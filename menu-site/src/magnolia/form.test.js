import { describe, expect, it } from 'vitest'
import { emptyGuest, resizeGuests, toPayload, validate } from './form'

const event = { availability: { slots: [{ id: 1, label: '21:00', free: 2 }, { id: 2, label: '22:00', free: 15 }] } }
const guest = { ...emptyGuest(), starter_option_id: 10, main_option_id: 20 }
const state = { name: 'Sofía', email: 'sofia@mail.com', phone: '11 5555 1234', slotId: 2, guests: [guest] }

describe('validate', () => {
  it('sin errores cuando está todo', () => {
    expect(validate(state, event)).toEqual({})
  })
  it('pide teléfono y mail válidos', () => {
    expect(validate({ ...state, phone: '' }, event)).toHaveProperty('phone')
    expect(validate({ ...state, email: 'sofia' }, event)).toHaveProperty('email')
  })
  it('pide la entrada y el principal de cada comensal', () => {
    expect(validate({ ...state, guests: [{ ...guest, main_option_id: null }] }, event)).toHaveProperty(['guests.0.main'])
  })
  it('no deja pedir más comensales que los lugares del horario', () => {
    expect(validate({ ...state, slotId: 1, guests: [guest, guest, guest] }, event)).toHaveProperty('guests_count')
  })
})

describe('resizeGuests', () => {
  it('agrega comensales vacíos y saca los últimos', () => {
    expect(resizeGuests([guest], 3)).toHaveLength(3)
    expect(resizeGuests([guest, emptyGuest()], 1)).toEqual([guest])
  })
})

describe('toPayload', () => {
  it('arma el cuerpo de la reserva', () => {
    const body = toPayload(state, 'req-1')
    expect(body).toMatchObject({ name: 'Sofía', slot_id: 2, client_request_id: 'req-1' })
    expect(body.guests[0]).toMatchObject({ starter_option_id: 10, main_option_id: 20, pairing: false })
  })
})
