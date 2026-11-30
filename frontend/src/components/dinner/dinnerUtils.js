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
  event: ['dinner', 'event'],
  kitchen: (slotId) => ['dinner', 'kitchen', slotId ?? 'all'],
  reservations: (filters) => ['dinner', 'reservations', filters],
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
