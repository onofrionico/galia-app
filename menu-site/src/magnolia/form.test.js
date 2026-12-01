import { describe, expect, it } from 'vitest'
import { emptyGuest, keepRequestId, resizeGuests, returnScreen, toPayload, validate } from './form'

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
  it('al niño le pide solo el plato infantil', () => {
    const kid = { ...emptyGuest(), is_child: true }
    const errors = validate({ ...state, guests: [kid] }, event)
    expect(errors).not.toHaveProperty(['guests.0.starter'])
    expect(errors['guests.0.main']).toBe('Elegí el menú infantil')
    expect(validate({ ...state, guests: [{ ...kid, main_option_id: 30 }] }, event)).toEqual({})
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
    expect(body.guests[0]).toMatchObject({ starter_option_id: 10, main_option_id: 20, pairing: false, is_child: false })
  })
  it('el niño va sin entrada ni maridaje', () => {
    const kid = { ...guest, is_child: true, main_option_id: 30, pairing: true }
    expect(toPayload({ ...state, guests: [kid] }, 'req-2').guests[0])
      .toMatchObject({ is_child: true, starter_option_id: null, main_option_id: 30, pairing: false })
  })
})

describe('returnScreen', () => {
  it('distingue confirmada de pagada sin lugar', () => {
    expect(returnScreen({ status: 'confirmada' })).toBe('confirmed')
    expect(returnScreen({ status: 'pagada_sin_lugar' })).toBe('no_seat')
    expect(returnScreen({ status: 'pendiente' })).toBe('waiting')
    expect(returnScreen({ status: 'vencida' })).toBe('waiting')
    expect(returnScreen(null)).toBe('waiting')
  })
})

describe('keepRequestId', () => {
  it('conserva el identificador si la reserva pudo haberse creado (sin conexión o error del servidor)', () => {
    expect(keepRequestId({ status: 0 })).toBe(true)
    expect(keepRequestId({ status: 502 })).toBe(true)
    expect(keepRequestId({ status: 409 })).toBe(false)
    expect(keepRequestId({ status: 400 })).toBe(false)
  })
})
