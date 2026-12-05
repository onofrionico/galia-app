import { argentinaToday, shiftDay } from '@/pos/utils/daySales'

// Semana de lunes a domingo (AAAA-MM-DD) según la fecha de Argentina.
// weekOffset 0 = esta semana, 1 = la próxima.
export function argentinaWeek(weekOffset = 0, now = new Date()) {
  const today = argentinaToday(now)
  const weekday = new Date(`${today}T12:00:00Z`).getUTCDay() // 0 = domingo
  const daysSinceMonday = (weekday + 6) % 7
  const start = shiftDay(today, weekOffset * 7 - daysSinceMonday)
  return { start, end: shiftDay(start, 6) }
}
