import api from './api'

const data = (request) => request.then((response) => response.data)
// La serie agrupa las ediciones (una cena por fecha); cada edición se maneja por su slug.
export const SERIES = 'magnolia'

// El cliente axios ya tiene /api/v1 como base.
const dinnerService = {
  listEditions: () => data(api.get(`/dinner/series/${SERIES}/editions`)),
  createEdition: (eventDate) => data(api.post(`/dinner/series/${SERIES}/editions`, { event_date: eventDate })),
  getEvent: (slug) => data(api.get(`/dinner/events/${slug}`)),
  updateEvent: (slug, body) => data(api.put(`/dinner/events/${slug}`, body)),
  cash: (slug) => data(api.get(`/dinner/events/${slug}/cash`)),
  kitchen: (slug, slotId) => data(api.get(`/dinner/events/${slug}/kitchen`, { params: slotId ? { slot_id: slotId } : {} })),
  listReservations: (slug, filters = {}) => data(api.get(`/dinner/events/${slug}/reservations`, { params: filters })),
  createReservation: (slug, body) => data(api.post(`/dinner/events/${slug}/reservations`, body)),
  cancelReservation: (id, reason, refundDeposit) => data(api.post(`/dinner/reservations/${id}/cancel`, { reason, refund_deposit: refundDeposit })),
  changeSlot: (id, slotId, notify) => data(api.post(`/dinner/reservations/${id}/slot`, { slot_id: slotId, notify })),
  loyaltyInvites: (slug) => data(api.get(`/dinner/events/${slug}/loyalty-invites`)),
  sendLoyaltyInvites: (slug) => data(api.post(`/dinner/events/${slug}/loyalty-invites`)),
  resendEmail: (id) => data(api.post(`/dinner/reservations/${id}/resend-email`)),
  createOption: (slug, body) => data(api.post(`/dinner/events/${slug}/options`, body)),
  updateOption: (id, body) => data(api.put(`/dinner/options/${id}`, body)),
  deleteOption: (id) => data(api.delete(`/dinner/options/${id}`)),
}

export default dinnerService
