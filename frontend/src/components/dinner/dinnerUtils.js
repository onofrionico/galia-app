import { useMutation, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '../../pos/utils/errors'

export const STATUS_LABEL = {
  pendiente: 'Pendiente',
  confirmada: 'Confirmada',
  vencida: 'Vencida',
  cancelada: 'Cancelada',
  pagada_sin_lugar: 'Pagada sin lugar',
}

export const STATUS_STYLE = {
  pendiente: 'bg-amber-100 text-amber-800',
  confirmada: 'bg-green-100 text-green-800',
  vencida: 'bg-gray-200 text-gray-700',
  cancelada: 'bg-gray-200 text-gray-700',
  pagada_sin_lugar: 'bg-red-100 text-red-800',
}

export const statusLabel = (status) => STATUS_LABEL[status] ?? status

export function guestNotes(guest) {
  const notes = []
  if (guest.pairing) notes.push('Maridaje')
  if (guest.gluten_free) notes.push('Sin TACC')
  if (guest.vegetarian) notes.push('Vegetariano')
  if (guest.allergies) notes.push(`Alergias: ${guest.allergies}`)
  return notes.join(' · ')
}

export const dinnerKeys = {
  all: ['dinner'],
  editions: ['dinner', 'editions'],
  event: (slug) => ['dinner', 'event', slug],
  cash: (slug) => ['dinner', 'cash', slug],
  kitchen: (slug, slotId) => ['dinner', 'kitchen', slug, slotId ?? 'all'],
  invites: (slug) => ['dinner', 'invites', slug],
  reservations: (slug, filters) => ['dinner', 'reservations', slug, filters],
}

// Mutación que invalida todo lo de la cena y devuelve el error como texto.
export function useDinnerMutation(fn) {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: fn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: dinnerKeys.all }),
  })
  return { ...mutation, errorText: mutation.error ? errorMessage(mutation.error) : '' }
}

const DAYS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb']

// "vie 11/12 · actual": la fecha viene como AAAA-MM-DD y se arma local para no correrla por la zona horaria.
export function editionLabel(edition) {
  const [y, m, d] = edition.event_date.split('-').map(Number)
  const day = DAYS[new Date(y, m - 1, d).getDay()]
  return `${day} ${String(d).padStart(2, '0')}/${String(m).padStart(2, '0')}${edition.is_current ? ' · actual' : ''}`
}

// ---- Reserva cargada a mano (WhatsApp, teléfono, en persona) ----

export function emptyGuest() {
  return { is_child: false, starter_option_id: '', main_option_id: '', dessert_option_id: '', pairing: false, gluten_free: false, vegetarian: false, allergies: '' }
}

export function resizeGuests(guests, count) {
  if (count <= guests.length) return guests.slice(0, count)
  return [...guests, ...Array.from({ length: count - guests.length }, emptyGuest)]
}

// Opciones activas del evento agrupadas por curso.
export function activeOptions(event) {
  const byCourse = {}
  for (const option of event.options ?? []) {
    if (option.is_active) (byCourse[option.course] ??= []).push(option)
  }
  return byCourse
}

// Qué curso elige el comensal en cada paso: mismas reglas que la landing y el backend.
// Niño: menú infantil (entrada y postre solo si hay cargados). Sin TACC: las opciones sin TACC de cada paso si hay;
// si no, las comunes (y postre solo si hay sin TACC). Común: entrada, principal y postre si hay postres.
export function guestCourses(options, guest) {
  const has = (course) => (options[course]?.length ?? 0) > 0
  if (guest.is_child) {
    return { starter: has('infantil_entrada') ? 'infantil_entrada' : null, main: 'infantil', dessert: has('infantil_postre') ? 'infantil_postre' : null }
  }
  if (guest.gluten_free) {
    return { starter: has('sin_tacc_entrada') ? 'sin_tacc_entrada' : 'entrada', main: has('sin_tacc') ? 'sin_tacc' : 'principal', dessert: has('sin_tacc_postre') ? 'sin_tacc_postre' : null }
  }
  return { starter: 'entrada', main: 'principal', dessert: has('postre') ? 'postre' : null }
}

// Total estimado para mostrar mientras se carga; el backend lo recalcula siempre.
export function estimateTotal(event, guests) {
  return guests.reduce((sum, g) => sum + (g.is_child ? Number(event.kids_menu_price ?? 0) : Number(event.menu_price) + (g.pairing ? Number(event.pairing_price) : 0)), 0)
}

export function estimateDeposit(event, total) {
  return Math.ceil((total * event.deposit_percent) / 100)
}

export function toManualPayload(state, options) {
  const id = (value) => (value === '' || value == null ? null : Number(value))
  return {
    name: state.name.trim(), phone: state.phone.trim() || null, email: state.email.trim() || null, notes: state.notes.trim() || null,
    slot_id: Number(state.slotId), deposit_mode: state.depositMode,
    ...(state.depositMode === 'link' ? { hold_hours: Number(state.holdHours) } : {}),
    guests: state.guests.map((g) => {
      const courses = guestCourses(options, g)
      return {
        is_child: g.is_child, starter_option_id: courses.starter ? id(g.starter_option_id) : null, main_option_id: id(g.main_option_id),
        dessert_option_id: courses.dessert ? id(g.dessert_option_id) : null, pairing: !g.is_child && g.pairing,
        gluten_free: g.gluten_free, vegetarian: g.vegetarian, allergies: g.allergies.trim() || null,
      }
    }),
  }
}

// Link de WhatsApp al cliente: con código de país (54…) o un número argentino de 10 dígitos (área + número, sin 0
// ni 15). Si no se puede saber el número internacional, null: queda el botón de copiar.
export function whatsappUrl(phone, text) {
  let digits = (phone ?? '').replace(/\D/g, '').replace(/^0/, '')
  if (digits.length === 10) digits = `549${digits}`
  else if (!digits.startsWith('54') || digits.length < 12) return null
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`
}
