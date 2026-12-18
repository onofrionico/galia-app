import api from './api'

const data = (request) => request.then((response) => response.data)

// El cliente axios ya tiene /api/v1 como base.
const giftCardService = {
  listBatches: () => data(api.get('/gift-cards/batches')),
  summary: () => data(api.get('/gift-cards/summary')),
  getBatch: (id) => data(api.get(`/gift-cards/batches/${id}`)),
  createBatch: (body) => data(api.post('/gift-cards/batches', body)),
  getCard: (id) => data(api.get(`/gift-cards/${id}`)),
  lookup: (code) => data(api.get('/gift-cards/lookup', { params: { code } })),
  saleMethods: () => data(api.get('/gift-cards/sale-methods')).then((d) => d.payment_methods),
  activate: (id, body) => data(api.post(`/gift-cards/${id}/activate`, body)),
  voidCard: (id, reason) => data(api.post(`/gift-cards/${id}/void`, { reason })),
  invoicePreview: (id) => data(api.get(`/gift-cards/${id}/invoice-preview`)),
  invoice: (id, customer, { print = true } = {}) => data(api.post(`/gift-cards/${id}/invoice`, { customer, print })),
}

export default giftCardService
