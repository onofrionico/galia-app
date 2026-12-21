import { parseAmount, round2 } from './money'
import { parseServerDate, timeLabel } from './time'

// Diferencia en vivo del arqueo (contado − esperado). Lo guardado lo calcula el backend.
export function countDifference(expected, text) {
  const counted = parseAmount(text)
  if (!Number.isFinite(counted)) return null
  return round2(counted - Number(expected))
}

export function differenceTone(diff) {
  if (diff == null) return null
  if (diff < 0) return 'missing'
  if (diff > 0) return 'over'
  return 'even'
}

// Lo contado lo carga quien cierra: el efectivo siempre, y cualquier medio con algo esperado.
export function countRequired(method) {
  return method.kind === 'cash' || Number(method.expected) !== 0
}

// Valida el cierre: los medios obligatorios (countRequired) se cargan y una diferencia exige nota.
// Un medio sin nada esperado puede quedar vacío y no se envía.
export function closeValidation(methods, texts, note) {
  const counts = []
  let hasDifference = false
  for (const method of methods) {
    const text = String(texts[method.payment_method_id] ?? '').trim()
    if (!text) {
      if (method.kind === 'cash') return { ok: false, error: 'Cargá lo contado en efectivo', counts: [] }
      if (countRequired(method)) return { ok: false, error: `Cargá lo contado en ${method.method_name}`, counts: [] }
      continue
    }
    const counted = parseAmount(text)
    if (!Number.isFinite(counted) || counted < 0) {
      return { ok: false, error: `Revisá lo contado en ${method.method_name}`, counts: [] }
    }
    if (round2(counted - Number(method.expected)) !== 0) hasDifference = true
    counts.push({ payment_method_id: method.payment_method_id, counted })
  }
  if (hasDifference && !String(note ?? '').trim()) {
    return { ok: false, error: 'Explicá la diferencia en la nota', counts: [] }
  }
  return { ok: true, error: null, counts }
}

// Totales de los conteos guardados de un cierre (esperado, contado y diferencia).
export function closeTotals(counts) {
  const sum = (key) => round2(counts.reduce((total, c) => total + Number(c[key]), 0))
  return { expected: sum('expected'), counted: sum('counted'), difference: sum('difference') }
}

// Totales en vivo del arqueo, mientras se carga lo contado. El esperado sale siempre; lo contado y la
// diferencia total, recién cuando todos los medios obligatorios (countRequired) tienen un número válido,
// para no mostrar como faltante lo que todavía no se contó. Un medio sin nada esperado y vacío suma 0.
export function liveCloseTotals(methods, texts) {
  let expected = 0
  let counted = 0
  let complete = true
  for (const method of methods) {
    expected += Number(method.expected)
    const text = String(texts[method.payment_method_id] ?? '').trim()
    if (!text) {
      if (countRequired(method)) complete = false
      continue
    }
    const value = parseAmount(text)
    if (Number.isFinite(value)) counted += value
    else complete = false
  }
  expected = round2(expected)
  if (!complete) return { expected, counted: null, difference: null }
  counted = round2(counted)
  return { expected, counted, difference: round2(counted - expected) }
}

// Frase de la diferencia total, con el sentido en palabras además del signo.
export function totalDifferenceLabel(difference, format) {
  if (difference == null) return null
  if (difference > 0) return `En total sobran ${format(difference)}`
  if (difference < 0) return `En total faltan ${format(-difference)}`
  return 'En total, lo contado coincide con el sistema'
}

// `today` (YYYY-MM-DD de Argentina): si la caja se abrió otro día, el texto lleva la fecha.
export function cashStatusLabel(register, formatTime = timeLabel, today = argentinaDate(new Date().toISOString())) {
  if (!register) return 'Sin caja configurada'
  if (!register.open_session) return 'Caja cerrada'
  const session = register.open_session
  const when = openedBeforeToday(session, today) ? dateTimeLabel(session.opened_at) : formatTime(session.opened_at)
  return `Caja abierta · desde ${when}`
}

// --- Apertura con hora anterior. Argentina no tiene horario de verano: el offset es siempre -03:00.
const AR_TZ = 'America/Argentina/Buenos_Aires'

function argentinaParts(date) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: AR_TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(date)
  return Object.fromEntries(parts.map((p) => [p.type, p.value]))
}

// Valor de un <input type="datetime-local"> (hora de Argentina) → ISO con offset para el backend.
export function toArgentinaIso(localValue) {
  if (!localValue) return null
  return `${localValue.slice(0, 16)}:00-03:00`
}

// Instante → valor de datetime-local en hora de Argentina ("YYYY-MM-DDTHH:mm").
export function argentinaLocalInput(date) {
  const p = argentinaParts(date)
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`
}

// "2026-11-26T08:00" → "26/11 08:00".
export function localInputLabel(localValue) {
  const [day, time] = localValue.split('T')
  const [, month, dd] = day.split('-')
  return `${dd}/${month} ${time.slice(0, 5)}`
}

// Hora UTC del backend → día de Argentina ("YYYY-MM-DD").
export function argentinaDate(iso) {
  const date = parseServerDate(iso)
  if (!date) return null
  const p = argentinaParts(date)
  return `${p.year}-${p.month}-${p.day}`
}

// Hora UTC del backend → "dd/mm HH:MM" en hora de Argentina.
export function dateTimeLabel(iso) {
  const date = parseServerDate(iso)
  return date ? localInputLabel(argentinaLocalInput(date)) : ''
}

export function openedBeforeToday(session, today) {
  return Boolean(session?.opened_at) && argentinaDate(session.opened_at) < today
}
