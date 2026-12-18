import { useQuery } from '@tanstack/react-query'
import { formatMoney } from '../../pos/utils/money'
import { ErrorText, input } from '../loyalty/shared'
import dinnerService from '../../services/dinnerService'
import { dinnerKeys, useDinnerMutation } from './dinnerUtils'

function Card({ label, value, hint }) {
  return (
    <div className="rounded-lg border p-3">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="text-xl font-bold text-galia-plum">{value}</p>
      {hint && <p className="text-xs text-gray-500">{hint}</p>}
    </div>
  )
}

const count = (n, one, many) => `${n} ${n === 1 ? one : many}`

// Caja del evento: lo que rindió la cena, aparte de los reportes mensuales del café.
export default function CashTab({ event }) {
  const { data, isLoading } = useQuery({ queryKey: dinnerKeys.cash(event.slug), queryFn: () => dinnerService.cash(event.slug) })
  const save = useDinnerMutation((productId) => dinnerService.updateEvent(event.slug, { product_id: productId }))
  if (isLoading || !data) return <p className="text-sm text-gray-500">Cargando…</p>
  const { deposits } = data
  return (
    <div className="space-y-4">
      <div className="rounded-lg border p-3">
        <label className="block text-sm font-medium" htmlFor="dinner-product">Producto de la cena en el POS</label>
        <p className="text-sm text-gray-500">
          Las ventas de ese día con este producto o con una seña aplicada son de la cena: suman acá y no en los reportes mensuales del café.
        </p>
        <select id="dinner-product" className={`${input} mt-2`} value={data.product_id ?? ''} disabled={save.isPending}
          onChange={(e) => save.mutate(e.target.value ? Number(e.target.value) : null)}>
          <option value="">Sin producto (solo las ventas con seña)</option>
          {data.products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <ErrorText>{save.errorText}</ErrorText>
      </div>

      <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
        <Card label="Total del evento" value={formatMoney(data.total)}
          hint="Ventas de la cena más las señas que no pasaron por el POS" />
        <Card label="Ventas de la cena" value={formatMoney(data.sales.total)} hint={count(data.sales.count, 'venta', 'ventas')} />
        <Card label="Cobrado en la noche" value={formatMoney(data.collected_total)} hint="Sin contar las señas" />
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <h3 className="mb-1 font-medium">Cobrado en la noche por medio de pago</h3>
          {data.collected.length === 0 && <p className="text-sm text-gray-500">Todavía no hay ventas cerradas de la cena.</p>}
          <table className="w-full text-sm">
            <tbody>
              {data.collected.map((row) => (
                <tr key={row.method} className="border-t">
                  <td className="py-2">{row.method}</td>
                  <td className="text-right">{formatMoney(row.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <h3 className="mb-1 font-medium">Señas online</h3>
          <table className="w-full text-sm">
            <tbody>
              <tr className="border-t"><td className="py-2">Cobradas ({deposits.paid.count})</td><td className="text-right">{formatMoney(deposits.paid.amount)}</td></tr>
              <tr className="border-t"><td className="py-2">Aplicadas en el POS ({deposits.applied.count})</td><td className="text-right">{formatMoney(deposits.applied.amount)}</td></tr>
              <tr className="border-t"><td className="py-2">Sin aplicar ({deposits.not_applied.count})</td><td className="text-right">{formatMoney(deposits.not_applied.amount)}</td></tr>
              <tr className="border-t"><td className="py-2">Canceladas sin devolver ({deposits.kept.count})</td><td className="text-right">{formatMoney(deposits.kept.amount)}</td></tr>
              <tr className="border-t"><td className="py-2">Canceladas y devueltas ({deposits.refunded.count})</td><td className="text-right">{formatMoney(deposits.refunded.amount)}</td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <p className="text-xs text-gray-500">
        La caja del día no cambia: lo que se cobra esa noche entra al arqueo como siempre. Las señas nunca pasan por el cajón.
      </p>
    </div>
  )
}
