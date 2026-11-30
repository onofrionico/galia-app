import { parseServerDate } from './time'

// Hora en Argentina, sin depender de la zona de la PC de la caja.
function argentinaTime(iso) {
  return parseServerDate(iso).toLocaleTimeString('es-AR', {
    hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'America/Argentina/Buenos_Aires',
  })
}

export function syncLabel(syncedAt) {
  return syncedAt ? `Fudo actualizado a las ${argentinaTime(syncedAt)}` : 'Fudo sin actualizar'
}

export function destinationLabel(line) {
  return line.payment_method_name ? `→ ${line.payment_method_name}` : 'Solo informativo'
}
