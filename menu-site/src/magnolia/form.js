const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

export function emptyGuest() {
  return { is_child: false, starter_option_id: null, main_option_id: null, pairing: false, gluten_free: false, vegetarian: false, allergies: '' }
}

export function resizeGuests(guests, count) {
  if (count <= guests.length) return guests.slice(0, count)
  return [...guests, ...Array.from({ length: count - guests.length }, emptyGuest)]
}

export const slotFree = (event, slotId) => event.availability.slots.find((s) => s.id === slotId)?.free ?? 0

// Errores por campo, en castellano. El backend valida igual.
export function validate(state, event) {
  const errors = {}
  if (!state.name.trim()) errors.name = 'Contanos tu nombre'
  if (!EMAIL_RE.test(state.email.trim())) errors.email = 'Revisá el mail'
  const digits = state.phone.replace(/\D/g, '')
  if (digits.length < 8 || digits.length > 15) errors.phone = 'Revisá el teléfono'
  if (!state.slotId) errors.slot = 'Elegí un horario'
  else if (state.guests.length > slotFree(event, state.slotId)) errors.guests_count = 'No quedan tantos lugares en ese horario'
  state.guests.forEach((guest, index) => {
    if (guest.is_child) {
      if (!guest.main_option_id) errors[`guests.${index}.main`] = 'Elegí el menú infantil'
      return
    }
    if (!guest.starter_option_id) errors[`guests.${index}.starter`] = 'Elegí la entrada'
    if (!guest.main_option_id) errors[`guests.${index}.main`] = 'Elegí el plato principal'
  })
  return errors
}

export function toPayload(state, clientRequestId) {
  return {
    name: state.name.trim(),
    email: state.email.trim(),
    phone: state.phone.trim(),
    slot_id: state.slotId,
    client_request_id: clientRequestId,
    guests: state.guests.map((g) => ({
      is_child: Boolean(g.is_child),
      starter_option_id: g.is_child ? null : g.starter_option_id,
      main_option_id: g.main_option_id,
      pairing: g.is_child ? false : g.pairing,
      gluten_free: g.gluten_free,
      vegetarian: g.vegetarian,
      allergies: g.allergies.trim() || null,
    })),
  }
}

// Qué pantalla mostrar al volver de Mercado Pago.
export function returnScreen(reservation) {
  if (reservation?.status === 'confirmada') return 'confirmed'
  if (reservation?.status === 'pagada_sin_lugar') return 'no_seat'
  return 'waiting'
}

// Sin conexión o error del servidor: la reserva pudo haberse creado igual, así que el reintento reusa el
// mismo identificador (el backend devuelve la misma reserva en lugar de apartar lugares de nuevo).
export const keepRequestId = (error) => !error?.status || error.status >= 500

export function newRequestId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `req-${Date.now()}-${Math.random().toString(36).slice(2)}`
}
