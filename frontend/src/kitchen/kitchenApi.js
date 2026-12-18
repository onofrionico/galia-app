import api from '@/services/api'

const data = (request) => request.then((response) => response.data)

export const kitchenApi = {
  stations: () => data(api.get('/kitchen/stations')).then((d) => d.stations),
  // watchOnly: modo "solo mirar", la consulta no cuenta como la pantalla conectada de la estación.
  board: (stationId, { watchOnly = false } = {}) =>
    data(api.get(`/kitchen/stations/${stationId}/board`, watchOnly ? { params: { solo_mirar: 1 } } : undefined)),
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
  board: (stationId, watchOnly = false) => ['kitchen', 'board', stationId, watchOnly ? 'watch' : 'live'],
  ready: ['kitchen', 'ready'],
}
