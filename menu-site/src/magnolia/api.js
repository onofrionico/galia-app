// Sin VITE_API_URL en producción no hay backend al que llamar (la carta es un sitio estático).
export function apiBase(env) {
  if (env.VITE_API_URL) return `${env.VITE_API_URL}/api/public/dinner`
  return env.PROD ? null : '/api/public/dinner'
}

const API = apiBase(import.meta.env)
export const SLUG = 'magnolia'

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.error || 'Algo salió mal, probá de nuevo')
    this.status = status
    this.body = body
  }
}

async function request(path, { method = 'GET', body } = {}) {
  if (!API) throw new ApiError(503, { error: 'Las reservas todavía no están disponibles.' })
  let resp
  try {
    resp = await fetch(`${API}${path}`, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, { error: 'Sin conexión. Revisá internet y probá de nuevo.' })
  }
  const data = await resp.json().catch(() => null)
  if (!resp.ok) throw new ApiError(resp.status, data)
  return data
}

export const dinnerApi = {
  event: () => request(`/${SLUG}`),
  reserve: (body) => request(`/${SLUG}/reservations`, { method: 'POST', body }),
  status: (code) => request(`/reservations/${encodeURIComponent(code)}`),
}
