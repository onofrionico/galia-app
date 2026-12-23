// Cuándo se canjea un premio: días de la semana, franja horaria y período (hora de Argentina).

// Días ISO, como los guarda el backend (1 = lunes … 7 = domingo).
export const WEEKDAYS = [
  { id: 1, label: 'Lun' }, { id: 2, label: 'Mar' }, { id: 3, label: 'Mié' }, { id: 4, label: 'Jue' },
  { id: 5, label: 'Vie' }, { id: 6, label: 'Sáb' }, { id: 7, label: 'Dom' },
]

export const EMPTY_SCHEDULE = { weekdays: [], available_from: '', available_until: '', starts_on: '', ends_on: '' }

// Valores del formulario a partir del premio guardado ('' donde no hay nada).
export function scheduleFrom(reward) {
  return {
    weekdays: reward?.weekdays ?? [],
    available_from: reward?.available_from ?? '',
    available_until: reward?.available_until ?? '',
    starts_on: reward?.starts_on ?? '',
    ends_on: reward?.ends_on ?? '',
  }
}

// Cuerpo para el backend: lo vacío va como null (sin límite).
export function scheduleBody(form) {
  return {
    weekdays: [...(form.weekdays ?? [])].sort((a, b) => a - b),
    available_from: form.available_from || null,
    available_until: form.available_until || null,
    starts_on: form.starts_on || null,
    ends_on: form.ends_on || null,
  }
}

// Texto de la columna "Cuándo" del admin.
export function scheduleSummary(reward) {
  if (reward.ended) return `Terminó (${reward.schedule})`
  return reward.schedule || 'Siempre'
}
