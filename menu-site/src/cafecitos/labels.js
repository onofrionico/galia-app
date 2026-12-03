// Qué premios le alcanzan al cliente y cuánto le falta para los demás.
export function reachable(balance, rewards) {
  const available = rewards.filter((r) => r.cost <= balance)
  const next = rewards.filter((r) => r.cost > balance).map((reward) => ({ reward, missing: reward.cost - balance }))
  return { available, next }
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
