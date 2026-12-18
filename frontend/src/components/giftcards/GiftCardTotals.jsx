import { formatMoney } from '../../pos/utils/money'
import { totalsBreakdown } from './giftCardUtils'

// Cuánto se vendió en gift cards, cuánto ya se canjeó y cuánto saldo queda dando vueltas.
export default function GiftCardTotals({ totals, title }) {
  const { redeemedPct, lost } = totalsBreakdown(totals)
  return (
    <div className="space-y-2">
      {title && <h2 className="text-sm font-semibold text-gray-600">{title}</h2>}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <div className="rounded-lg border p-3">
          <p className="text-xs text-gray-500">Vendido</p>
          <p className="text-xl font-bold">{formatMoney(totals.loaded_total)}</p>
          <p className="text-xs text-gray-500">{totals.sold} {totals.sold === 1 ? 'tarjeta' : 'tarjetas'}</p>
        </div>
        <div className="rounded-lg border p-3">
          <p className="text-xs text-gray-500">Canjeado</p>
          <p className="text-xl font-bold">{formatMoney(totals.redeemed_total)}</p>
          <p className="text-xs text-gray-500">{redeemedPct}% de lo vendido</p>
        </div>
        <div className="rounded-lg border border-galia-plum/40 bg-galia-plum/5 p-3">
          <p className="text-xs text-gray-500">Saldo pendiente</p>
          <p className="text-xl font-bold text-galia-plum">{formatMoney(totals.outstanding)}</p>
          <p className="text-xs text-gray-500">en {totals.active} {totals.active === 1 ? 'tarjeta' : 'tarjetas'} con saldo</p>
        </div>
      </div>
      {lost.length > 0 && (
        <p className="text-xs text-gray-500">
          Además: {lost.map(([label, amount]) => `${label} ${formatMoney(amount)}`).join(' · ')}.
        </p>
      )}
    </div>
  )
}
