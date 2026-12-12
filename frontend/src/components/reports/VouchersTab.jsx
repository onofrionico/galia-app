import { AlertTriangle, RefreshCw } from 'lucide-react'
import { monthSpan, realCost } from '../vouchers/voucherUtils'

// Reporte de campañas de vouchers canjeados en el período: gasto de los tickets contra lo regalado y costo real.
export default function VouchersTab({ data, loading, error, formatCurrency }) {
  if (loading) {
    return <div className="flex items-center justify-center p-12"><RefreshCw className="animate-spin text-blue-500" size={32} /></div>
  }
  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg p-4 flex items-center gap-3">
        <AlertTriangle className="text-red-500 flex-shrink-0" size={20} />
        <p className="text-red-700">{error}</p>
      </div>
    )
  }
  if (!data) return null

  const { campaigns, totals } = data
  const total = realCost(totals.real_cost)
  const rate = totals.cost_rate !== null
    ? `${totals.cost_rate.toString().replace('.', ',')} % (gastos directos sobre ventas, ${monthSpan(totals.cost_rate_from, totals.cost_rate_to)})`
    : 'sin datos (faltan ventas o gastos directos de los últimos 3 meses)'

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Kpi label="Vouchers canjeados" value={totals.redeemed} />
        <Kpi label="Regalado en vouchers" value={formatCurrency(totals.discount_total)} />
        <Kpi label="Gasto total de los tickets" value={formatCurrency(totals.ticket_subtotal)}
          hint={`Pagaron aparte ${formatCurrency(totals.paid_by_customers)}`} />
        <Kpi label={total ? total.label : 'Costo real'} value={total ? formatCurrency(total.amount) : '—'}
          tone={total ? total.tone : ''} />
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-x-auto">
        {campaigns.length === 0 ? (
          <p className="p-6 text-sm text-gray-500">No hubo canjes de vouchers en el período.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left text-gray-500">
              <tr>
                <th className="px-4 py-2">Campaña</th>
                <th className="px-4 py-2 text-right">Canjeados</th>
                <th className="px-4 py-2 text-right">Regalado</th>
                <th className="px-4 py-2 text-right">Gasto de los tickets</th>
                <th className="px-4 py-2 text-right">Pagaron aparte</th>
                <th className="px-4 py-2 text-right">Ticket promedio</th>
                <th className="px-4 py-2 text-right">Costo real</th>
              </tr>
            </thead>
            <tbody>
              {campaigns.map((c) => {
                const cost = realCost(c.real_cost)
                return (
                  <tr key={c.id} className="border-t">
                    <td className="px-4 py-2 font-medium">{c.name}
                      <span className="block text-xs font-normal text-gray-500">Vouchers de {formatCurrency(c.amount)} · {c.issued} emitidos</span></td>
                    <td className="px-4 py-2 text-right">{c.redeemed}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(c.discount_total)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(c.ticket_subtotal)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(c.paid_by_customers)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(c.average_ticket)}
                      {c.break_even_ticket ? <span className="block text-xs text-gray-500">equilibrio {formatCurrency(c.break_even_ticket)}</span> : null}</td>
                    <td className={`px-4 py-2 text-right font-semibold ${cost ? cost.tone : ''}`}>
                      {cost ? `${cost.label === 'Ganancia' ? '+' : ''}${formatCurrency(cost.amount)}` : '—'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>

      <p className="text-xs text-gray-500">
        Cuenta los vouchers canjeados en ventas cerradas del período. Costo real = gasto de los tickets × costo de
        mercadería − lo que pagaron aparte; en verde, la campaña dejó plata. Costo de mercadería: {rate}. No incluye
        el costo del sorteo ni si el cliente volvió después.
      </p>
    </div>
  )
}

function Kpi({ label, value, hint, tone = '' }) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-4">
      <p className="text-sm text-gray-500">{label}</p>
      <p className={`text-2xl font-bold ${tone || 'text-gray-900'}`}>{value}</p>
      {hint ? <p className="text-xs text-gray-500">{hint}</p> : null}
    </div>
  )
}
