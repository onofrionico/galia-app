import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { posCashApi } from '../api/posApi'
import { posKeys } from '../hooks/keys'
import { useCashMutation } from '../hooks/useCash'
import NumericKeypad from '../modals/NumericKeypad'
import Modal from '../ui/Modal'
import { btn } from '../ui/buttons'
import { closeTotals, closeValidation, countDifference, countRequired, differenceTone, liveCloseTotals, totalDifferenceLabel } from '../utils/cashMath'
import { applyKey } from '../utils/keypad'
import { syncLabel } from '../utils/fudoSummary'
import { formatMoney } from '../utils/money'

const TONES = { missing: 'text-red-700', over: 'text-amber-700', even: 'text-gray-500' }

const signed = (value) => `${value > 0 ? '+' : ''}${formatMoney(value)}`

// Resultado del cierre: lo que esperaba el sistema contra lo que cargó quien cerró, medio por medio.
export function CloseSummaryModal({ result, onClose }) {
  const totals = closeTotals(result.counts)
  const differences = result.counts.filter((c) => c.difference !== 0)
  return (
    <Modal title="Caja cerrada" onClose={onClose} size="md"
      footer={<button type="button" className={btn('primary', 'w-full')} onClick={onClose}>Listo</button>}>
      {/* text-left: la pantalla de caja cerrada centra el texto y el modal lo heredaría */}
      <div className="text-left">
        <p className={`mb-3 rounded-lg p-3 text-sm font-medium ${differences.length
          ? 'bg-red-50 text-red-800' : 'bg-green-50 text-green-800'}`}>
          {differences.length
            ? `Hay diferencia en ${differences.map((c) => c.method_name).join(', ')}: quedó registrada con la nota.`
            : 'Lo contado coincide con lo que registró el sistema.'}
        </p>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-gray-500">
              <th className="py-1">Medio</th><th className="text-right">Sistema</th>
              <th className="text-right">Contado</th><th className="text-right">Diferencia</th>
            </tr>
          </thead>
          <tbody>
            {result.counts.map((c) => (
              <tr key={c.payment_method_id} className="border-t">
                <td className="py-2 font-medium">{c.method_name}</td>
                <td className="text-right">{formatMoney(c.expected)}</td>
                <td className="text-right">{formatMoney(c.counted)}</td>
                <td className={`text-right font-medium ${TONES[differenceTone(c.difference)]}`}>{signed(c.difference)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t-2 font-semibold">
              <td className="py-2">Total</td>
              <td className="text-right">{formatMoney(totals.expected)}</td>
              <td className="text-right">{formatMoney(totals.counted)}</td>
              <td className={`text-right ${TONES[differenceTone(totals.difference)]}`}>{signed(totals.difference)}</td>
            </tr>
          </tfoot>
        </table>
        {result.closing_note && <p className="mt-3 rounded-lg bg-gray-50 p-3 text-sm">Nota: {result.closing_note}</p>}
      </div>
    </Modal>
  )
}

export default function CloseSessionModal({ session, refreshing = false, onClose, onClosed }) {
  const methods = session.summary.methods
  const [texts, setTexts] = useState({})
  const [focused, setFocused] = useState(methods.find((m) => m.kind === 'cash')?.payment_method_id ?? null)
  const [fresh, setFresh] = useState(true)
  const [note, setNote] = useState('')
  const { run, busy } = useCashMutation()
  const queryClient = useQueryClient()
  const sessionId = session.id
  // Al abrir, se traen de Fudo las ventas del turno y se relee la sesión: lo esperado y las ventas abiertas pueden
  // haber cambiado. `reread` cubre el primer render, antes de que `refreshing` (isFetching) pase a true.
  // Si Fudo falla, el cierre sigue con un aviso.
  const [reread, setReread] = useState(false)
  const [fudoWarning, setFudoWarning] = useState(null)
  useEffect(() => {
    let active = true
    posCashApi.fudoSync(sessionId)
      .then((result) => { if (active && !result.ok) setFudoWarning(result.error) })
      .catch(() => { if (active) setFudoWarning('No se pudieron traer las ventas de Fudo') })
      .then(() => queryClient.invalidateQueries({ queryKey: posKeys.cashSession(sessionId) }))
      .finally(() => { if (active) setReread(true) })
    return () => { active = false }
  }, [queryClient, sessionId])
  const fudoLine = !reread
    ? 'Trayendo ventas de Fudo…'
    : fudoWarning
      ? `${fudoWarning} (${session.summary.fudo_synced_at ? syncLabel(session.summary.fudo_synced_at).replace('Fudo actualizado a las', 'última actualización') : 'sin actualizar'})`
      : syncLabel(session.summary.fudo_synced_at)
  const validation = closeValidation(methods, texts, note)
  const live = liveCloseTotals(methods, texts)
  // Con ventas abiertas se puede contar y ver la diferencia (control parcial en el cambio de turno),
  // pero no confirmar el cierre: el backend también lo rechaza.
  const openSales = session.summary.open_sales

  const setText = (id, value) => setTexts((current) => ({ ...current, [id]: value }))
  const onKey = (key) => {
    if (focused == null) return
    setText(focused, applyKey(texts[focused] ?? '', key, fresh))
    setFresh(false)
  }
  const submit = async () => {
    if (!validation.ok) return
    const result = await run(() => posCashApi.close(session.id, { counts: validation.counts, note: note.trim() || null }))
    if (result) onClosed(result)
  }

  return (
    <Modal title="Cerrar caja" onClose={onClose} size="lg">
      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-500"><th>Medio</th><th>Sistema</th><th>Contado</th><th>Diferencia</th></tr>
            </thead>
            <tbody>
              {methods.map((m) => {
                const diff = countDifference(m.expected, texts[m.payment_method_id] ?? '')
                return (
                  <tr key={m.payment_method_id} className="border-t">
                    <td className="py-2 font-medium">{m.method_name}</td>
                    <td>{formatMoney(m.expected)}</td>
                    <td>
                      <input inputMode="decimal" value={texts[m.payment_method_id] ?? ''}
                        placeholder={countRequired(m) ? 'Obligatorio' : formatMoney(0)}
                        onFocus={() => { setFocused(m.payment_method_id); setFresh(true) }}
                        onChange={(e) => { setText(m.payment_method_id, e.target.value); setFresh(false) }}
                        className={`w-28 rounded-lg border px-2 py-1 ${focused === m.payment_method_id ? 'border-galia-plum' : 'border-gray-300'}`} />
                    </td>
                    <td className={TONES[differenceTone(diff)] ?? 'text-gray-400'}>
                      {diff == null ? '—' : signed(diff)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
            <tfoot>
              <tr className="border-t-2 font-semibold">
                <td className="py-2">Total</td>
                <td>{formatMoney(live.expected)}</td>
                <td className="px-2">{live.counted == null ? '—' : formatMoney(live.counted)}</td>
                <td className={TONES[differenceTone(live.difference)] ?? 'text-gray-400'}>
                  {live.difference == null ? '—' : signed(live.difference)}
                </td>
              </tr>
            </tfoot>
          </table>
          <p className={`mt-2 text-sm font-medium ${TONES[differenceTone(live.difference)] ?? 'text-gray-500'}`}>
            {totalDifferenceLabel(live.difference, formatMoney) ?? 'La diferencia total aparece cuando cargues todos los medios con ventas.'}
          </p>
          <label className="mt-4 block text-sm font-medium text-gray-700">Nota
            <textarea rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)}
              className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2" />
          </label>
          {!validation.ok && <p className="mt-2 text-sm text-amber-700">{validation.error}</p>}
          <p className={`mt-2 text-xs ${fudoWarning ? 'text-amber-700' : 'text-gray-500'}`}>{fudoLine}</p>
        </div>
        <div>
          <NumericKeypad onKey={onKey} />
          <button type="button" className={btn('primary', 'mt-3 w-full text-lg')}
            disabled={busy || !reread || refreshing || !validation.ok || openSales > 0}
            onClick={submit}>
            Confirmar cierre
          </button>
          {openSales > 0 && (
            <p className="mt-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
              Hay {openSales} {openSales === 1 ? 'venta abierta' : 'ventas abiertas'}: podés contar y ver la diferencia,
              pero para cerrar la caja cobralas o anulalas. <Link to="/pos" className="underline">Ir al plano</Link>
            </p>
          )}
        </div>
      </div>
    </Modal>
  )
}
