import { formatMoney } from '../utils/money'
import { destinationLabel, syncLabel } from '../utils/fudoSummary'

// Ventas de Fudo (PedidosYa) asignadas a la caja y total vendido en el turno. `action` es un botón opcional.
export default function FudoSalesBlock({ summary, action = null, warning = null }) {
  const lines = summary.fudo ?? []
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">Ventas por Fudo</h3>
        <div className="flex items-center gap-3 text-xs text-gray-500">
          <span>{syncLabel(summary.fudo_synced_at)}</span>
          {action}
        </div>
      </div>
      {warning && <p className="mt-2 text-sm text-amber-700">{warning}</p>}
      {lines.length === 0
        ? <p className="mt-2 text-sm text-gray-500">No hay ventas de Fudo en este turno.</p>
        : (
          <table className="mt-2 w-full text-sm">
            <tbody>
              {lines.map((line) => (
                <tr key={line.method_name} className="border-t first:border-0">
                  <td className="py-1">{line.method_name}</td>
                  <td className="text-gray-500">{line.count}</td>
                  <td className="text-right">{formatMoney(line.amount)}</td>
                  <td className="pl-3 text-xs text-gray-500">{destinationLabel(line)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      {summary.fudo_unmapped?.length > 0 && (
        <p className="mt-2 text-sm text-amber-700">Hay medios de Fudo sin configurar: {summary.fudo_unmapped.join(', ')}</p>
      )}
      <p className="mt-3 flex justify-between border-t pt-2 font-semibold text-galia-plum">
        <span>Total vendido en el turno</span><span>{formatMoney(summary.turn_total ?? 0)}</span>
      </p>
    </section>
  )
}
