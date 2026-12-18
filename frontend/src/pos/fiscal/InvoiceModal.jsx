import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { posFiscalApi } from '../api/posApi'
import { posKeys } from '../hooks/keys'
import Modal from '../ui/Modal'
import { btn } from '../ui/buttons'
import { useToast } from '../ui/Toasts'
import { errorMessage } from '../utils/errors'
import { DOC_TYPES, IVA_CONDITIONS, customerPayload, previewSummary, validateCustomer } from './invoiceForm'

const EMPTY = { mode: 'anonymous', docType: 'DNI', docNumber: '', name: '', ivaCondition: 'consumidor_final', address: '' }

const ALERT_STYLE = { danger: 'bg-red-50 text-red-800', warning: 'bg-amber-50 text-amber-900' }

// Facturar una venta cerrada: consumidor final o con datos (con sugerencias de clientes guardados).
// Si los pagos van a distintas razones sociales, se emite una factura por cada una (en orden).
// print false: no se imprime en caja (desde Ventas, para ventas pasadas).
// `source` factura otra cosa que una venta del POS con la misma pantalla (la venta de una gift card):
// { key, preview(), issue(customer, emitterId, options) }.
export default function InvoiceModal({ saleId, onClose, onDone, print = true, source = null }) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [results, setResults] = useState(null)
  const [suggestions, setSuggestions] = useState([])
  const { data: preview, isLoading, isError } = useQuery({
    queryKey: source ? source.key : posKeys.fiscalPreview(saleId),
    queryFn: source ? source.preview : () => posFiscalApi.preview(saleId),
  })
  const set = (patch) => { setForm((f) => ({ ...f, ...patch })); setError('') }

  useEffect(() => {
    const q = form.mode === 'identified' ? (form.docNumber || form.name).trim() : ''
    if (q.length < 2) { setSuggestions([]); return undefined }
    const id = setTimeout(() => { posFiscalApi.customers(q).then(setSuggestions).catch(() => setSuggestions([])) }, 250)
    return () => clearTimeout(id)
  }, [form.mode, form.docNumber, form.name])

  const refresh = () => {
    if (source) {
      queryClient.invalidateQueries({ queryKey: source.key })
      source.onChange?.()
      return
    }
    queryClient.invalidateQueries({ queryKey: posKeys.sale(saleId) })
    queryClient.invalidateQueries({ queryKey: posKeys.fiscal })
  }

  const groups = preview?.groups ?? []

  // Una factura por razón social. Se corta si una queda sin confirmar o falla: la siguiente no se puede
  // emitir hasta resolverla.
  const submit = async () => {
    const problem = validateCustomer(form)
    if (problem) return setError(problem)
    setBusy(true)
    const done = []
    for (const group of groups) {
      try {
        const invoice = source
          ? await source.issue(customerPayload(form), group.emitter_id, { print })
          : await posFiscalApi.issue(saleId, customerPayload(form), group.emitter_id, { print })
        done.push({ group, invoice })
        if (invoice.print_warning) toast.error(invoice.print_warning)
        if (invoice.status !== 'authorized') break
      } catch (err) {
        done.push({ group, invoice: err?.response?.data?.invoice ?? null, error: errorMessage(err) })
        break
      }
    }
    refresh()
    setBusy(false)
    if (done.length === 1 && !done[0].invoice) {
      setError(done[0].error)  // nada emitido (ej. datos del cliente): se corrige en el formulario
      return undefined
    }
    setResults(done)
    return undefined
  }

  const verify = async (index) => {
    setBusy(true)
    try {
      const invoice = await posFiscalApi.verify(results[index].invoice.id)
      setResults(results.map((r, i) => (i === index ? { ...r, invoice } : r)))
      refresh()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const finish = () => { onDone?.(results?.map((r) => r.invoice).filter(Boolean)); onClose() }
  const testing = groups.some((g) => g.environment === 'homologacion') || (!groups.length && preview?.environment === 'homologacion')
  const title = `Facturar${testing ? ' · PRUEBA' : ''}`

  if (results) {
    const missing = groups.length - results.filter((r) => r.invoice?.status === 'authorized').length
    return (
      <Modal title={title} onClose={finish} size="sm"
        footer={<button type="button" className={btn('primary', 'w-full')} onClick={finish}>Listo</button>}>
        <ul className="space-y-3">
          {results.map(({ group, invoice, error: failure }, index) => (
            <li key={group.emitter_id ?? index} className="space-y-1 rounded-lg border p-3">
              {groups.length > 1 && <p className="text-xs font-medium uppercase text-gray-500">{group.emitter_name}</p>}
              {invoice?.status === 'authorized' && (
                <div className="text-center">
                  <p className="text-lg font-semibold">{invoice.label}</p>
                  <p className="text-sm text-gray-600">CAE {invoice.cae}</p>
                  {print && !invoice.print_warning && <p className="text-sm text-gray-600">Se está imprimiendo en caja.</p>}
                  {!print && <p className="text-sm text-gray-600">No se imprimió: la podés reimprimir desde Comprobantes.</p>}
                </div>
              )}
              {invoice?.status === 'pending' && (
                <div className="space-y-2">
                  <p className="rounded-lg bg-amber-50 p-3 text-amber-900">No pudimos confirmar con ARCA. Tocá Verificar en unos segundos.</p>
                  <button type="button" className={btn('secondary', 'w-full')} disabled={busy} onClick={() => verify(index)}>Verificar</button>
                </div>
              )}
              {invoice?.status === 'rejected' && <p className="rounded-lg bg-red-50 p-3 text-red-800">{invoice.error}</p>}
              {!invoice && failure && <p className="rounded-lg bg-red-50 p-3 text-red-800">{failure}</p>}
            </li>
          ))}
        </ul>
        {missing > 0 && groups.length > 1 && (
          <p className="mt-3 text-sm text-gray-700">Quedan facturas por emitir: volvé a tocar Facturar en la venta cuando esté resuelto.</p>
        )}
        {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
      </Modal>
    )
  }

  const canIssue = groups.length > 0 && groups.every((g) => g.ready) && !preview?.pending_invoice
  const thresholds = groups.map((g) => g.requires_id_from).filter(Boolean).map(Number)
  return (
    <Modal title={title} onClose={onClose} size="md"
      footer={(
        <button type="button" className={btn('primary', 'w-full')} disabled={busy || isLoading || !canIssue} onClick={submit}>
          {busy ? 'Emitiendo…' : groups.length > 1 ? `Emitir ${groups.length} facturas` : 'Emitir factura'}
        </button>
      )}>
      {isLoading && <p className="text-gray-500">Calculando…</p>}
      {isError && <p className="text-red-700">No se pudo preparar la factura.</p>}
      {preview && (
        <div className="space-y-4">
          {groups.length === 0 && !preview.ready && (
            <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Falta configurar la facturación: {preview.missing.join(', ')}</p>
          )}
          {(preview.active_invoices ?? []).map((inv) => (
            <p key={inv.id} className="text-sm text-gray-700">Ya emitida: {inv.label} ({inv.emitter_name}).</p>
          ))}
          {preview.pending_invoice && <p className="text-sm text-amber-900">Hay una factura sin confirmar: verificala desde la venta.</p>}
          {groups.length === 0 && <p className="font-medium">{previewSummary(preview)}</p>}
          {groups.length > 1 && (
            <p className="text-sm text-gray-700">Los pagos van a distintas razones sociales: se emite una factura por cada una.</p>
          )}
          {groups.map((group) => (
            <div key={group.emitter_id ?? 'none'} className="space-y-1">
              <p className="font-medium">
                {group.emitter_name ? `${group.emitter_name} · Factura ${group.letter}: ` : ''}{previewSummary(preview, group)}
              </p>
              {!group.ready && (
                <p className="rounded-lg bg-amber-50 p-2 text-sm text-amber-900">Falta configurar: {group.missing.join(', ')}</p>
              )}
              {group.limit_alert && (
                <p className={`rounded-lg p-2 text-sm ${ALERT_STYLE[group.limit_alert.level] ?? 'bg-gray-50'}`}>{group.limit_alert.message}</p>
              )}
            </div>
          ))}
          <div className="flex gap-2">
            {[['anonymous', 'Consumidor final'], ['identified', 'Con datos']].map(([mode, label]) => (
              <button key={mode} type="button" onClick={() => set({ mode })}
                className={btn(form.mode === mode ? 'primary' : 'secondary', 'flex-1')}>{label}</button>
            ))}
          </div>
          {form.mode === 'anonymous' && thresholds.length > 0 && (
            <p className="text-xs text-gray-500">
              Desde ${Math.min(...thresholds).toLocaleString('es-AR')} hay que identificar al cliente.
            </p>
          )}
          {form.mode === 'identified' && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="text-sm">Documento
                <div className="mt-1 flex gap-2">
                  <select value={form.docType} onChange={(e) => set({ docType: e.target.value })} className="rounded border px-2 py-2">
                    {DOC_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                  <input value={form.docNumber} inputMode="numeric" onChange={(e) => set({ docNumber: e.target.value })}
                    className="w-full rounded border px-2 py-2" />
                </div>
              </label>
              <label className="text-sm">Nombre o razón social
                <input value={form.name} onChange={(e) => set({ name: e.target.value })} className="mt-1 w-full rounded border px-2 py-2" />
              </label>
              {suggestions.length > 0 && (
                <ul className="col-span-full divide-y rounded border text-sm">
                  {suggestions.map((c) => (
                    <li key={c.id}>
                      <button type="button" className="w-full px-3 py-2 text-left hover:bg-gray-50"
                        onClick={() => {
                          set({ docType: c.doc_type, docNumber: c.doc_number, name: c.name, ivaCondition: c.iva_condition, address: c.address ?? '' })
                          setSuggestions([])
                        }}>
                        {c.name} · {c.doc_type} {c.doc_number}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <label className="text-sm">Condición frente al IVA
                <select value={form.ivaCondition} onChange={(e) => set({ ivaCondition: e.target.value })} className="mt-1 w-full rounded border px-2 py-2">
                  {IVA_CONDITIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              </label>
              <label className="text-sm">Domicilio (opcional)
                <input value={form.address} onChange={(e) => set({ address: e.target.value })} className="mt-1 w-full rounded border px-2 py-2" />
              </label>
            </div>
          )}
          {error && <p className="text-sm text-red-700">{error}</p>}
        </div>
      )}
    </Modal>
  )
}
