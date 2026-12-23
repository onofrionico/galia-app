// Qué premios le alcanzan al cliente y cuánto le falta para los demás.
export function reachable(balance, rewards) {
  const available = rewards.filter((r) => r.cost <= balance)
  const next = rewards.filter((r) => r.cost > balance).map((reward) => ({ reward, missing: reward.cost - balance }))
  return { available, next }
}

// Días y horarios de un premio que no se canjea siempre: "Solo lun a jue · de 13 a 16 h · hasta 1/3/2027".
export function scheduleNote(reward) {
  return reward?.schedule ? `Solo ${reward.schedule}` : null
}

// Opciones de "¿Cómo nos conociste?" (los valores son los que acepta el backend).
export const REFERRAL_OPTIONS = [
  { value: 'instagram', label: 'Instagram' },
  { value: 'recomendacion', label: 'Me lo recomendó alguien' },
  { value: 'paso_por_la_puerta', label: 'Pasé por la puerta' },
  { value: 'google', label: 'Google / Maps' },
  { value: 'otro', label: 'Otro' },
]

// Arma el cuerpo de datos de perfil para el backend: saca lo vacío que es opcional.
export function profileBody({ phone = '', birthDate = '', referral = '' }) {
  const body = {}
  if (phone.trim()) body.phone = phone.trim()
  if (birthDate) body.birth_date = birthDate
  if (referral) body.referral_source = referral
  return body
}

// El próximo premio que todavía no alcanza: el más barato de los que faltan.
export function nextGoal(balance, rewards) {
  const pending = rewards.filter((r) => r.cost > balance)
  if (pending.length === 0) return null
  const reward = pending.reduce((a, b) => (b.cost < a.cost ? b : a))
  return { reward, missing: reward.cost - balance }
}

// Sellos de la tarjeta: uno por cafecito hasta 20; si el premio cuesta más, 10 sellos que se llenan en proporción.
export function stamps(balance, cost) {
  if (!cost || cost <= 0) return { total: 0, filled: 0 }
  if (cost <= 20) return { total: cost, filled: Math.min(balance, cost) }
  return { total: 10, filled: Math.min(10, Math.floor((balance * 10) / cost)) }
}

// Si el premio se puede canjear en este momento (los que no traen el dato se toman como disponibles).
export function availableNow(reward) {
  return reward?.available_now !== false
}
