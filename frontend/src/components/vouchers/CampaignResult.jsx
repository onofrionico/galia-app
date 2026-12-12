import { formatMoney } from '../../pos/utils/money'
import { monthSpan, realCost } from './voucherUtils'

function Stat({ label, value, hint, tone = 'text-gray-900' }) {
  return (
    <div className="rounded-lg border p-2">
      <p className={`text-lg font-bold ${tone}`}>{value}</p>
      <p className="text-xs text-gray-500">{label}</p>
      {hint ? <p className="text-[11px] text-gray-400">{hint}</p> : null}
    </div>
  )
}

// Resultado de una campaña: lo que gastaron quienes canjearon contra lo que regalamos.
export default function CampaignResult({ economics: eco, amount }) {
  if (!eco) return null
  const cost = realCost(eco.real_cost)
  const rateText = eco.cost_rate !== null
    ? `Costo de mercadería: ${eco.cost_rate.toString().replace('.', ',')} % (gastos directos sobre ventas, ${monthSpan(eco.cost_rate_from, eco.cost_rate_to)}).`
    : 'Sin ventas o gastos directos de los últimos 3 meses: no se puede estimar el costo de mercadería.'

  return (
    <section className="space-y-2">
      <h3 className="font-semibold">Resultado de la campaña</h3>
      {eco.redeemed === 0 ? (
        <p className="text-sm text-gray-500">Todavía no hay canjes en ventas cerradas.
          {eco.break_even_ticket ? ` Para que un canje no nos cueste, el ticket tiene que llegar a ${formatMoney(eco.break_even_ticket)}.` : ''}</p>
      ) : (
        <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
          <Stat label="Gasto total de los tickets" value={formatMoney(eco.ticket_subtotal)}
            hint={`${eco.tickets} ${eco.tickets === 1 ? 'ticket' : 'tickets'}${eco.people ? ` · ${eco.people} personas` : ''}`} />
          <Stat label="Pagaron aparte del voucher" value={formatMoney(eco.paid_by_customers)}
            hint={`Regalamos ${formatMoney(eco.discount_total)}`} />
          <Stat label="Ticket promedio por voucher" value={formatMoney(eco.average_ticket)}
            hint={eco.break_even_ticket ? `Equilibrio: ${formatMoney(eco.break_even_ticket)}` : null} />
          {cost ? (
            <Stat label={cost.label} value={formatMoney(cost.amount)} tone={cost.tone}
              hint={`Mercadería ${formatMoney(eco.merchandise_cost)} − pagado ${formatMoney(eco.paid_by_customers)}`} />
          ) : (
            <Stat label="Costo real" value="—" hint="Falta el costo de mercadería" />
          )}
        </div>
      )}
      <p className="text-xs text-gray-500">
        Costo real = gasto de los tickets × costo de mercadería − lo que pagaron aparte. Si da negativo, la campaña dejó plata.
        {amount ? ` Un voucher de ${formatMoney(amount)} que cubre todo el ticket cuesta solo su mercadería.` : ''} {rateText}
      </p>
    </section>
  )
}
