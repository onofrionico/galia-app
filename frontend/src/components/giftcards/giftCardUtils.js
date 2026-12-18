import { useMutation, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '../../pos/utils/errors'

export const GIFT_STATUS_LABEL = {
  inactive: 'Sin habilitar',
  active: 'Con saldo',
  depleted: 'Sin saldo',
  expired: 'Vencida',
  voided: 'Anulada',
}

export const GIFT_STATUS_STYLE = {
  inactive: 'bg-gray-100 text-gray-700',
  active: 'bg-green-100 text-green-800',
  depleted: 'bg-gray-200 text-gray-700',
  expired: 'bg-red-100 text-red-800',
  voided: 'bg-red-100 text-red-800',
}

export const MOVEMENT_LABEL = {
  load: 'Carga al venderla',
  redeem: 'Consumo',
  redeem_reversal: 'Consumo anulado',
}

// Factura de la venta de la tarjeta (ver services/gift_cards/invoicing.py).
export const INVOICE_STATE_LABEL = {
  none: '—',
  external: 'La factura otro sistema',
  to_invoice: 'Sin facturar',
  pending: 'Sin confirmar',
  invoiced: 'Facturada',
}

export const giftCardKeys = {
  all: ['gift-cards'],
  invoicePreview: (id) => ['gift-cards', 'invoice-preview', id],
  batches: ['gift-cards', 'batches'],
  summary: ['gift-cards', 'summary'],
  batch: (id) => ['gift-cards', 'batch', id],
  card: (id) => ['gift-cards', 'card', id],
  saleMethods: ['gift-cards', 'sale-methods'],
}

// Lo que se imprime de una tanda: las tarjetas sin habilitar (las vendidas ya están en manos del cliente).
export function printableCards(batch) {
  return (batch?.cards ?? []).filter((card) => card.status === 'inactive')
}

export function printableKey(batch, withBack) {
  const ids = printableCards(batch).map((card) => card.id).join(',')
  return ids ? `${ids}|${withBack ? 'back' : 'front'}` : ''
}

// Monto que se propone al cobrar con gift card: lo que alcance del saldo de la tarjeta, sin pasar el de la venta.
export function suggestedAmount(cardBalance, saleBalance) {
  const card = Number(cardBalance) || 0
  const sale = Number(saleBalance) || 0
  return Math.max(0, Math.min(card, sale))
}

// Mutación que invalida todo el módulo y devuelve el error como texto.
export function useGiftCardMutation(fn) {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: fn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: giftCardKeys.all }),
  })
  return { ...mutation, errorText: mutation.error ? errorMessage(mutation.error) : '' }
}

// Porcentaje canjeado y saldos que ya no se pueden usar (vencidos o de tarjetas anuladas).
export function totalsBreakdown(totals) {
  const loaded = Number(totals?.loaded_total) || 0
  const redeemedPct = loaded > 0 ? Math.round((Number(totals.redeemed_total) / loaded) * 100) : 0
  const lost = [['saldo vencido sin usar', totals?.expired_balance], ['saldo de tarjetas anuladas', totals?.voided_balance]]
    .filter(([, amount]) => Number(amount) > 0)
  return { redeemedPct, lost }
}
