import api from '@/services/api'

const data = (request) => request.then((response) => response.data)

export const kitchenApi = {
  stations: () => data(api.get('/kitchen/stations')).then((d) => d.stations),
  board: (stationId) => data(api.get(`/kitchen/stations/${stationId}/board`)),
  advanceTicket: (id) => data(api.post(`/kitchen/tickets/${id}/advance`)),
  backTicket: (id) => data(api.post(`/kitchen/tickets/${id}/back`)),
  ack: (id) => data(api.post(`/kitchen/tickets/${id}/ack`)),
  advanceItem: (id) => data(api.post(`/kitchen/items/${id}/advance`)),
  backItem: (id) => data(api.post(`/kitchen/items/${id}/back`)),
  // Camarero y caja.
  ready: () => data(api.get('/kitchen/ready')),
  deliverTicket: (id) => data(api.post(`/kitchen/tickets/${id}/deliver`)),
  deliverSale: (saleId) => data(api.post(`/kitchen/sales/${saleId}/deliver`)),
}

export const kitchenKeys = {
  stations: ['kitchen', 'stations'],
  board: (stationId) => ['kitchen', 'board', stationId],
  ready: ['kitchen', 'ready'],
}
