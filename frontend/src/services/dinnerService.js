import api from './api'

const data = (request) => request.then((response) => response.data)
const SLUG = 'magnolia'

// El cliente axios ya tiene /api/v1 como base.
const dinnerService = {
  getEvent: () => data(api.get(`/dinner/events/${SLUG}`)),
  updateEvent: (body) => data(api.put(`/dinner/events/${SLUG}`, body)),
  kitchen: (slotId) => data(api.get(`/dinner/events/${SLUG}/kitchen`, { params: slotId ? { slot_id: slotId } : {} })),
  listReservations: (filters = {}) => data(api.get(`/dinner/events/${SLUG}/reservations`, { params: filters })),
  cancelReservation: (id, reason, refundDeposit) => data(api.post(`/dinner/reservations/${id}/cancel`, { reason, refund_deposit: refundDeposit })),
  resendEmail: (id) => data(api.post(`/dinner/reservations/${id}/resend-email`)),
  createOption: (body) => data(api.post(`/dinner/events/${SLUG}/options`, body)),
  updateOption: (id, body) => data(api.put(`/dinner/options/${id}`, body)),
  deleteOption: (id) => data(api.delete(`/dinner/options/${id}`)),
}

export default dinnerService
