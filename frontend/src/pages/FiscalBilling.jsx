import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { posFiscalApi } from '@/pos/api/posApi'
import { posKeys } from '@/pos/hooks/keys'
import { formatMoney } from '@/pos/utils/money'

const MONTHS = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
// Estado contra el límite: color + ícono + texto (nunca solo color).
const STATUS = {
  ok: { label: 'Dentro del límite', icon: '✓', badge: 'bg-green-100 text-green-800', bar: 'bg-green-600' },
  projected_over: { label: 'Al ritmo actual se pasa', icon: '!', badge: 'bg-amber-100 text-amber-900', bar: 'bg-amber-500' },
  warning: { label: 'Cerca del límite', icon: '!', badge: 'bg-amber-100 text-amber-900', bar: 'bg-amber-500' },
  exceeded: { label: 'Límite superado', icon: '✕', badge: 'bg-red-100 text-red-800', bar: 'bg-red-600' },
  no_limit: { label: 'Sin límite cargado', icon: '–', badge: 'bg-gray-100 text-gray-700', bar: 'bg-gray-400' },
}
const ALERT = { danger: 'bg-red-50 text-red-800', warning: 'bg-amber-50 text-amber-900', info: 'bg-blue-50 text-blue-900' }

function Stat({ label, value, hint }) {
  return (
    <div className="rounded-lg bg-gray-50 p-3">
      <p className="text-xs text-gray-600">{label}</p>
      <p className="text-lg font-semibold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-gray-500">{hint}</p>}
    </div>
  )
}

// Barras por mes (una sola serie: sin leyenda; el título la nombra). Tooltip nativo por barra.
function MonthlyBars({ months, budget, year, currentMonth }) {
  const values = months.map((m) => Number(m.net))
  const top = Math.max(1, ...values)
  // La línea del máximo por mes se dibuja solo si entra en la escala de lo facturado (no la aplasta).
  const showBudget = budget != null && Number(budget) <= top * 1.5
  const max = showBudget ? Math.max(top, Number(budget)) : top
  return (
    <div>
      <p className="mb-1 text-sm font-medium">Facturado por mes (neto de notas de crédito)</p>
      <div className="relative flex h-32 items-end gap-1 border-b border-gray-300" role="img"
        aria-label={`Facturado por mes en ${year}`}>
        {showBudget && (
          <div className="pointer-events-none absolute inset-x-0 border-t border-dashed border-gray-500"
            style={{ bottom: `${(Number(budget) / max) * 100}%` }}>
            <span className="absolute -top-4 right-0 bg-white px-1 text-[10px] text-gray-600">máx. por mes {formatMoney(budget)}</span>
          </div>
        )}
        {months.map((m) => (
          <div key={m.month} className="group flex h-full flex-1 items-end" title={`${MONTHS[m.month - 1]}: ${formatMoney(m.net)}`}>
            <div className={`w-full rounded-t ${m.month === currentMonth ? 'bg-galia-plum' : 'bg-galia-plum/60'} group-hover:bg-galia-plum`}
              style={{ height: `${Math.max(0, values[m.month - 1]) / max * 100}%`, minHeight: values[m.month - 1] > 0 ? 2 : 0 }} />
          </div>
        ))}
      </div>
      <div className="mt-1 flex gap-1 text-center text-[10px] text-gray-500">
        {MONTHS.map((name) => <span key={name} className="flex-1">{name}</span>)}
      </div>
    </div>
  )
}

function EmitterCard({ item, currentYear }) {
  const [showTable, setShowTable] = useState(false)
  const status = STATUS[item.status] ?? STATUS.no_limit
  const pct = item.used_pct ?? 0
  const isCurrent = item.year === currentYear
  return (
    <section className="space-y-4 rounded-xl bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <div className="mr-auto">
          <h2 className="text-lg font-semibold">{item.name}{item.is_default ? ' ★' : ''}</h2>
          <p className="text-xs text-gray-500">{[item.business_name, item.cuit && `CUIT ${item.cuit}`].filter(Boolean).join(' · ')}</p>
        </div>
        {item.environment === 'homologacion' && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-900">Pruebas (sin validez fiscal)</span>}
        {!item.is_active && <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs">Desactivada</span>}
        <span className={`rounded-full px-2 py-0.5 text-sm font-medium ${status.badge}`}>{status.icon} {status.label}</span>
      </div>

      {item.annual_limit != null && (
        <div>
          <div className="flex justify-between text-sm">
            <span>{formatMoney(item.total)} de {formatMoney(item.annual_limit)}</span>
            <span className="tabular-nums">{pct.toLocaleString('es-AR')}%</span>
          </div>
          <div className="relative mt-1 h-3 overflow-hidden rounded-full bg-gray-100" role="meter" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}
            aria-label="Usado del límite anual">
            <div className={`h-full rounded-full ${status.bar}`} style={{ width: `${Math.min(100, pct)}%` }} />
            <div className="absolute inset-y-0 w-0.5 bg-gray-700" style={{ left: `${item.limit_warning_pct}%` }} title={`Aviso al ${item.limit_warning_pct}%`} />
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat label={`Facturado ${item.year}`} value={formatMoney(item.total)} />
        {item.annual_limit != null ? (
          <Stat label="Queda hasta el límite" value={formatMoney(item.remaining)} />
        ) : (
          <Stat label="Límite anual" value="Sin cargar" hint={<Link to="/admin/fiscal" className="underline">Cargarlo</Link>} />
        )}
        {isCurrent && item.monthly_budget != null && (
          <Stat label="Para no pasarte, por mes" value={formatMoney(item.monthly_budget)}
            hint={`${item.months_left} ${item.months_left === 1 ? 'mes' : 'meses'} (incluye este) · este mes: ${formatMoney(item.current_month)}`} />
        )}
        {isCurrent && (
          <Stat label="Proyección a fin de año" value={formatMoney(item.projection ?? 0)} hint={`Promedio ${formatMoney(item.monthly_average)} / mes`} />
        )}
        <Stat label="Últimos 12 meses" value={formatMoney(item.last_12_months)} hint="Hasta hoy" />
      </div>

      {item.alerts.length > 0 && (
        <ul className="space-y-1">
          {item.alerts.map((a) => <li key={a.message} className={`rounded-lg p-2 text-sm ${ALERT[a.level] ?? ''}`}>{a.message}</li>)}
        </ul>
      )}

      <MonthlyBars months={item.months} budget={isCurrent ? item.monthly_budget : null} year={item.year}
        currentMonth={isCurrent ? new Date().getMonth() + 1 : null} />
      <button type="button" className="text-sm underline" onClick={() => setShowTable(!showTable)}>
        {showTable ? 'Ocultar tabla' : 'Ver tabla por mes'}
      </button>
      {showTable && (
        <table className="w-full text-sm">
          <thead className="text-left text-gray-600">
            <tr><th className="py-1">Mes</th><th className="py-1 text-right">Facturas</th><th className="py-1 text-right">Notas de crédito</th><th className="py-1 text-right">Neto</th></tr>
          </thead>
          <tbody className="divide-y tabular-nums">
            {item.months.map((m) => (
              <tr key={m.month}>
                <td className="py-1">{MONTHS[m.month - 1]}</td>
                <td className="py-1 text-right">{formatMoney(m.invoiced)}</td>
                <td className="py-1 text-right">{Number(m.credited) ? `−${formatMoney(m.credited)}` : '-'}</td>
                <td className="py-1 text-right font-medium">{formatMoney(m.net)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

// Finanzas → Facturación por razón social (admin): cuánto factura cada una contra su límite anual.
export default function FiscalBilling() {
  const currentYear = new Date().getFullYear()
  const [year, setYear] = useState(currentYear)
  const { data, isLoading, isError } = useQuery({ queryKey: posKeys.fiscalBilling(year), queryFn: () => posFiscalApi.billing(year) })

  return (
    <div className="max-w-4xl space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <h1 className="mr-auto text-3xl">Facturación por razón social</h1>
        <label className="text-sm">Año
          <select className="ml-2 rounded border px-2 py-1" value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {[0, 1, 2, 3].map((d) => <option key={d} value={currentYear - d}>{currentYear - d}</option>)}
          </select>
        </label>
        <Link to="/admin/fiscal" className="text-sm underline">Razones sociales y límites</Link>
      </div>
      <p className="text-sm text-gray-600">
        Comprobantes autorizados del entorno activo de cada razón social, por fecha de comprobante. Las notas de crédito restan.
      </p>
      {isLoading && <p>Cargando…</p>}
      {isError && <p className="text-red-700">No se pudo cargar la facturación.</p>}
      {data && data.emitters.length === 0 && <p className="text-gray-600">Todavía no hay razones sociales configuradas.</p>}
      {data && data.emitters.length > 1 && (
        <p className="font-medium">Total facturado en producción {data.year}: {formatMoney(data.total_produccion)}</p>
      )}
      {data?.emitters.map((item) => <EmitterCard key={item.emitter_id} item={item} currentYear={currentYear} />)}
    </div>
  )
}
