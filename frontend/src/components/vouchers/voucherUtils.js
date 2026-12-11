import { useMutation, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '../../pos/utils/errors'

export const STATUS_LABEL = {
  available: 'Disponible',
  in_use: 'En uso',
  redeemed: 'Canjeado',
  expired: 'Vencido',
  voided: 'Anulado',
}

export const voucherKeys = {
  all: ['vouchers'],
  batches: ['vouchers', 'batches'],
  batch: (id) => ['vouchers', 'batch', id],
}

// Al imprimir se oculta la app entera (display:none, para que no sume páginas en blanco) y queda solo
// la hoja de vouchers, que vive en un portal bajo <body>. Los fondos de la marca se fuerzan a imprimir.
export const PRINT_CSS = `
@media screen { #voucher-print-portal { display: none; } }
@media print {
  @page { size: A4; margin: 8mm; }
  #root { display: none !important; }
  #voucher-print-portal { display: block; }
  #voucher-print-portal, #voucher-print-portal * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .voucher-page { break-after: page; }
  .voucher-page:last-child { break-after: auto; }
}`

// Identifica el conjunto de vouchers imprimibles: si cambia (por ejemplo, uno se canjea), hay que regenerar los QR.
export function availableKey(batch) {
  return batch.vouchers.filter((v) => v.status === 'available').map((v) => v.id).join(',')
}

// Lo que hay que esperar antes de imprimir: los vouchers disponibles y si se imprime el dorso (otra imagen a cargar).
export function printKey(batch, withBack) {
  const key = availableKey(batch)
  return key ? `${key}|${withBack ? 'back' : 'front'}` : ''
}

// Páginas de `size` elementos: la hoja A4 lleva 8 vouchers.
export function chunk(list, size) {
  const pages = []
  for (let i = 0; i < list.length; i += size) pages.push(list.slice(i, i + size))
  return pages
}

// '2026-12-31' → '31/12/2026'
export function formatExpiry(isoDate) {
  if (!isoDate) return '—'
  const [year, month, day] = isoDate.split('-')
  return `${day}/${month}/${year}`
}

// Mutación que invalida todo el módulo y devuelve el error como texto.
export function useVoucherMutation(fn) {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: fn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: voucherKeys.all }),
  })
  return { ...mutation, errorText: mutation.error ? errorMessage(mutation.error) : '' }
}

// Costo real de una campaña (mercadería servida − lo que pagaron aparte). Negativo = la campaña dejó plata.
export function realCost(value) {
  if (value === null || value === undefined) return null
  const amount = Number(value) || 0
  return amount < 0
    ? { label: 'Ganancia', amount: -amount, tone: 'text-green-700' }
    : { label: 'Costo real', amount, tone: amount > 0 ? 'text-red-700' : 'text-gray-900' }
}

// '2026-09-01', '2026-11-30' → 'sept a nov 2026'
const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sept', 'oct', 'nov', 'dic']
export function monthSpan(from, to) {
  if (!from || !to) return ''
  const [fy, fm] = from.split('-').map(Number)
  const [ty, tm] = to.split('-').map(Number)
  const start = fy === ty ? MONTHS[fm - 1] : `${MONTHS[fm - 1]} ${fy}`
  return `${start} a ${MONTHS[tm - 1]} ${ty}`
}
