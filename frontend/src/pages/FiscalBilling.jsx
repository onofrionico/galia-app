import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '@/pos/utils/errors'
import { posFiscalApi } from '@/pos/api/posApi'
import { posKeys } from '@/pos/hooks/keys'
import { formatMoney } from '@/pos/utils/money'

const MONTHS = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
// Estado contra el límite: color + ícono + texto (nunca solo color).
const STATUS = {
  ok: { label: 'Dentro del tope', icon: '✓', badge: 'bg-green-100 text-green-800', bar: 'bg-green-600' },
  projected_over: { label: 'Al ritmo actual se pasa al corte', icon: '!', badge: 'bg-amber-100 text-amber-900', bar: 'bg-amber-500' },
  warning: { label: 'Cerca del tope', icon: '!', badge: 'bg-amber-100 text-amber-900', bar: 'bg-amber-500' },
  exceeded: { label: 'Tope superado', icon: '✕', badge: 'bg-red-100 text-red-800', bar: 'bg-red-600' },
  no_limit: { label: 'Sin tope cargado', icon: '–', badge: 'bg-gray-100 text-gray-700', bar: 'bg-gray-400' },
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

const isCurrent = (m, current) => Boolean(current) && m.year === current.year && m.month === current.month

// Barras por mes (una sola serie: sin leyenda; el título la nombra). Tooltip nativo por barra.
function MonthlyBars({ months, budget, label, current }) {
  const values = months.map((m) => Number(m.net))
  const top = Math.max(1, ...values)
  // La línea del máximo por mes se dibuja solo si entra en la escala de lo facturado (no la aplasta).
  const showBudget = budget != null && Number(budget) <= top * 1.5
  const max = showBudget ? Math.max(top, Number(budget)) : top
  return (
    <div>
      <p className="mb-1 text-sm font-medium">Facturado por mes (neto de notas de crédito)</p>
      <div className="relative flex h-32 items-end gap-1 border-b border-gray-300" role="img"
        aria-label={`Facturado por mes, ${label}`}>
        {showBudget && (
          <div className="pointer-events-none absolute inset-x-0 border-t border-dashed border-gray-500"
            style={{ bottom: `${(Number(budget) / max) * 100}%` }}>
            <span className="absolute -top-4 right-0 bg-white px-1 text-[10px] text-gray-600">máx. por mes {formatMoney(budget)}</span>
          </div>
        )}
        {months.map((m, i) => (
          <div key={`${m.year}-${m.month}`} className="group flex h-full flex-1 items-end"
            title={`${MONTHS[m.month - 1]} ${m.year}: ${formatMoney(m.net)}`}>
            <div className={`w-full rounded-t ${isCurrent(m, current) ? 'bg-galia-plum' : 'bg-galia-plum/60'} group-hover:bg-galia-plum`}
              style={{ height: `${Math.max(0, values[i]) / max * 100}%`, minHeight: values[i] > 0 ? 2 : 0 }} />
          </div>
        ))}
      </div>
      <div className="mt-1 flex gap-1 text-center text-[10px] text-gray-500">
        {months.map((m, i) => (
          <span key={`${m.year}-${m.month}`} className="flex-1">{MONTHS[m.month - 1]}{i === 0 || m.month === 1 ? ` ${String(m.year).slice(2)}` : ''}</span>
        ))}
      </div>
    </div>
  )
}

const SYNC_ROUNDS = 30  // cada pedido trae hasta ~20 s de comprobantes; se repite mientras falte

const dateTime = (iso) => new Date(`${iso}${iso.endsWith('Z') ? '' : 'Z'}`).toLocaleString('es-AR', { dateStyle: 'short', timeStyle: 'short' })
const day = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('es-AR')

const plural = (n, one, many) => `${n.toLocaleString('es-AR')} ${n === 1 ? one : many}`

function importText(result) {
  const parts = [`${plural(result.inserted, 'comprobante nuevo', 'comprobantes nuevos')}`]
  if (result.updated) parts.push(`${plural(result.updated, 'corregido', 'corregidos')}`)
  if (result.unchanged) parts.push(`${plural(result.unchanged, 'que ya estaba', 'que ya estaban')}`)
  return `Importado (${day(result.date_from)} al ${day(result.date_to)}): ${parts.join(', ')}.`
}

// De dónde salen los números: ARCA (fuente de verdad: sincronización o archivo de "Mis Comprobantes") o, si
// nunca se trajo nada, lo emitido desde Galia.
function SourceBar({ item }) {
  const queryClient = useQueryClient()
  const [progress, setProgress] = useState(null)
  const [busy, setBusy] = useState(null)  // 'sync' | 'import'
  const [showHelp, setShowHelp] = useState(false)
  const lastImport = item.sync.last_import
  const refresh = () => queryClient.invalidateQueries({ queryKey: posKeys.fiscal })
  const sync = async () => {
    setBusy('sync')
    setProgress({ text: 'Consultando ARCA…' })
    try {
      for (let round = 0; round < SYNC_ROUNDS; round += 1) {
        const result = await posFiscalApi.arcaSync(item.emitter_id)
        if (result.error) { setProgress({ error: result.error }); break }
        if (result.complete) { setProgress({ text: `Listo: ${plural(result.fetched, 'comprobante nuevo', 'comprobantes nuevos')} de otros sistemas.` }); break }
        setProgress({ text: `Trayendo comprobantes… faltan ${result.pending.toLocaleString('es-AR')}` })
        if (round === SYNC_ROUNDS - 1) setProgress({ text: 'Sigue pendiente: tocá de nuevo para seguir trayendo.' })
      }
    } catch (err) {
      setProgress({ error: errorMessage(err) })
    }
    setBusy(null)
    refresh()
  }
  const importFile = async (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setBusy('import')
    setProgress({ text: `Importando ${file.name}…` })
    try {
      const result = await posFiscalApi.arcaImport(item.emitter_id, file)
      setProgress({ text: importText(result), skipped: result.skipped, skippedRows: result.skipped_rows })
    } catch (err) {
      setProgress({ error: errorMessage(err) })
    }
    setBusy(null)
    refresh()
  }
  return (
    <div className="space-y-1 rounded-lg border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        {item.source === 'arca' ? (
          <span className="mr-auto">
            <span className="font-medium">Fuente: ARCA</span>
            {item.sync.synced_at && ` · sincronizado ${dateTime(item.sync.synced_at)}`}
            {lastImport && ` · último archivo: ${day(lastImport.date_from)} al ${day(lastImport.date_to)}`}
            {item.sync.pending > 0 && ` · faltan traer ${item.sync.pending.toLocaleString('es-AR')} comprobantes`}
          </span>
        ) : (
          <span className="mr-auto text-amber-900">
            <span className="font-medium">Fuente: solo Galia.</span> Falta lo facturado con otros sistemas: importá el archivo de ARCA o sincronizá.
          </span>
        )}
        <label className={`cursor-pointer rounded border px-3 py-1 focus-within:ring-2 focus-within:ring-galia-plum ${busy ? 'pointer-events-none opacity-50' : ''}`}>
          Importar archivo de ARCA
          <input type="file" accept=".csv,.txt,.xlsx" className="sr-only" disabled={Boolean(busy)} onChange={importFile} />
        </label>
        <button type="button" disabled={Boolean(busy)} className="rounded border px-3 py-1 disabled:opacity-50" onClick={sync}>
          {busy === 'sync' ? 'Sincronizando…' : 'Sincronizar con ARCA'}
        </button>
        <button type="button" className="text-xs underline" aria-expanded={showHelp} onClick={() => setShowHelp(!showHelp)}>¿Cómo?</button>
      </div>
      {showHelp && (
        <div className="space-y-1 rounded bg-gray-50 p-2 text-gray-700">
          <p><span className="font-medium">Importar archivo (recomendado, trae todo):</span> en ARCA entrá a «Mis Comprobantes» → «Emitidos»,
            elegí el período (podés bajar de a un año), consultá y descargá el CSV o el Excel. Subilo acá en la razón social de ese CUIT.
            Si importás de nuevo un período, se actualiza sin duplicar.</p>
          <p><span className="font-medium">Sincronizar:</span> consulta por web service los puntos de venta habilitados para web services
            (Galia y otros sistemas como MercadoPago). Lo emitido desde Comprobantes en línea o la app Facturador puede no aparecer.</p>
        </div>
      )}
      {item.source === 'arca' && !item.covers_period && item.sync.since && (
        <p className="text-amber-900">De ARCA hay datos desde el {day(item.sync.since)}: este período puede estar incompleto. Importá el archivo desde el inicio del período.</p>
      )}
      {item.sync.error && !progress && <p className="text-red-700">Última sincronización: {item.sync.error}</p>}
      {progress?.error && <p className="text-red-700">{progress.error}</p>}
      {progress?.text && <p className="text-gray-600">{progress.text}</p>}
      {progress?.skipped > 0 && (
        <details className="text-amber-900">
          <summary>{plural(progress.skipped, 'fila no se pudo leer', 'filas no se pudieron leer')}</summary>
          <ul className="ml-4 list-disc">
            {progress.skippedRows.map((row) => <li key={row.line}>Fila {row.line}: {row.reason}</li>)}
          </ul>
        </details>
      )}
    </div>
  )
}

function EmitterCard({ item }) {
  const [showTable, setShowTable] = useState(false)
  const status = STATUS[item.status] ?? STATUS.no_limit
  const pct = item.used_pct ?? 0
  const live = item.in_progress
  const today = new Date()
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
            aria-label="Usado del tope">
            <div className={`h-full rounded-full ${status.bar}`} style={{ width: `${Math.min(100, pct)}%` }} />
            <div className="absolute inset-y-0 w-0.5 bg-gray-700" style={{ left: `${item.limit_warning_pct}%` }} title={`Aviso al ${item.limit_warning_pct}%`} />
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat label="Facturado en el período" value={formatMoney(item.total)}
          hint={item.source === 'arca' && Number(item.other_systems_total)
            ? `${item.period.label} · incluye ${formatMoney(item.other_systems_total)} de otros sistemas`
            : item.period.label} />
        {item.annual_limit != null ? (
          <Stat label="Queda hasta el tope" value={formatMoney(item.remaining)} />
        ) : (
          <Stat label="Tope" value="Sin cargar" hint={<Link to="/admin/fiscal" className="underline">Cargarlo</Link>} />
        )}
        {live && item.monthly_budget != null && (
          <Stat label={`Para no pasarte, por mes hasta ${item.period.cut}`} value={formatMoney(item.monthly_budget)}
            hint={`${item.months_left} ${item.months_left === 1 ? 'mes' : 'meses'} (incluye este) · este mes: ${formatMoney(item.current_month)}`} />
        )}
        {live && (
          <Stat label={`Proyección al corte de ${item.period.cut}`} value={formatMoney(item.projection ?? 0)}
            hint={`Promedio ${formatMoney(item.monthly_average)} / mes`} />
        )}
        <Stat label={`Corte anterior (${item.previous.cut})`} value={formatMoney(item.previous.total)}
          hint={item.previous.exceeded ? 'Por encima del tope actual' : item.previous.label.replace(/ \(corte.*$/, '')} />
      </div>

      <SourceBar item={item} />

      {item.alerts.length > 0 && (
        <ul className="space-y-1">
          {item.alerts.map((a) => <li key={a.message} className={`rounded-lg p-2 text-sm ${ALERT[a.level] ?? ''}`}>{a.message}</li>)}
        </ul>
      )}

      <MonthlyBars months={item.months} budget={live ? item.monthly_budget : null} label={item.period.label}
        current={live ? { year: today.getFullYear(), month: today.getMonth() + 1 } : null} />
      <button type="button" className="text-sm underline" onClick={() => setShowTable(!showTable)}>
        {showTable ? 'Ocultar tabla' : 'Ver tabla por mes'}
      </button>
      {showTable && (
        <table className="w-full text-sm">
          <thead className="text-left text-gray-600">
            <tr><th className="py-1">Mes</th><th className="py-1 text-right">Facturas</th><th className="py-1 text-right">Notas de crédito</th><th className="py-1 text-right">Neto</th>{item.source === 'arca' && <th className="py-1 text-right">De otros sistemas</th>}</tr>
          </thead>
          <tbody className="divide-y tabular-nums">
            {item.months.map((m) => (
              <tr key={`${m.year}-${m.month}`}>
                <td className="py-1">{MONTHS[m.month - 1]} {m.year}</td>
                <td className="py-1 text-right">{formatMoney(m.invoiced)}</td>
                <td className="py-1 text-right">{Number(m.credited) ? `−${formatMoney(m.credited)}` : '-'}</td>
                <td className="py-1 text-right font-medium">{formatMoney(m.net)}</td>
                {item.source === 'arca' && <td className="py-1 text-right">{formatMoney(m.other_systems)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

// Finanzas → Facturación por razón social (admin): cuánto factura cada una contra su tope, por período de
// recategorización del monotributo (julio–junio y enero–diciembre).
export default function FiscalBilling() {
  const [period, setPeriod] = useState('')  // vacío: el que termina en el próximo corte
  const { data, isLoading, isError } = useQuery({
    queryKey: posKeys.fiscalBilling(period), queryFn: () => posFiscalApi.billing(period || undefined), placeholderData: (prev) => prev,
  })

  return (
    <div className="max-w-4xl space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <h1 className="mr-auto text-3xl">Facturación por razón social</h1>
        <label className="text-sm">Período
          <select className="ml-2 rounded border px-2 py-1" value={period || data?.period.key || ''} onChange={(e) => setPeriod(e.target.value)}>
            {(data?.periods ?? []).map((p, i) => <option key={p.key} value={p.key}>{p.label}{i === 0 ? ' · actual' : ''}</option>)}
          </select>
        </label>
        <Link to="/admin/fiscal" className="text-sm underline">Razones sociales y límites</Link>
      </div>
      <p className="text-sm text-gray-600">
        El tope se controla como en la recategorización del monotributo: en el corte de junio se miran los 12 meses de julio a junio,
        y en el de diciembre, de enero a diciembre. La fuente es ARCA: se cuentan los comprobantes autorizados de todos los puntos de venta del CUIT, también los que
        emiten otros sistemas (las notas de crédito restan). Se actualiza a mano: importando el archivo de «Mis Comprobantes» o sincronizando.
      </p>
      {isLoading && <p>Cargando…</p>}
      {isError && <p className="text-red-700">No se pudo cargar la facturación.</p>}
      {data && data.emitters.length === 0 && <p className="text-gray-600">Todavía no hay razones sociales configuradas.</p>}
      {data && data.emitters.length > 1 && (
        <p className="font-medium">Total facturado en producción hacia el corte de {data.period.cut}: {formatMoney(data.total_produccion)}</p>
      )}
      {data?.emitters.map((item) => <EmitterCard key={item.emitter_id} item={item} />)}
    </div>
  )
}
