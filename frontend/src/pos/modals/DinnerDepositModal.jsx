import { useEffect, useState } from 'react'
import Modal from '../ui/Modal'
import { btn } from '../ui/buttons'
import { posApi } from '../api/posApi'
import { errorMessage } from '../utils/errors'
import { formatMoney } from '../utils/money'

// Cena Magnolia: aplicar la seña pagada online a la venta de la mesa. No entra al cajón.
export default function DinnerDepositModal({ sale, busy, onApply, onClose }) {
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [error, setError] = useState('')
  const [searching, setSearching] = useState(false)

  useEffect(() => {
    const text = q.trim()
    if (text.length < 2) {
      setResults([])
      return undefined
    }
    setSearching(true)
    const timer = setTimeout(() => {
      posApi.searchDinnerReservations(text)
        .then((rows) => { setResults(rows); setError('') })
        .catch((e) => setError(errorMessage(e)))
        .finally(() => setSearching(false))
    }, 300)
    return () => clearTimeout(timer)
  }, [q])

  const footer = (
    <div className="flex justify-end">
      <button type="button" className={btn('secondary')} onClick={onClose}>Volver</button>
    </div>
  )

  return (
    <Modal title="Seña de reserva" onClose={onClose} size="sm" footer={footer}>
      <p className="text-sm text-gray-600">Buscá la reserva de la cena por código, nombre o teléfono. Saldo de la venta: {formatMoney(sale.balance)}.</p>
      <label className="mt-3 block">
        <span className="text-sm font-medium text-gray-700">Buscar</span>
        <input value={q} onChange={(e) => setQ(e.target.value)} autoFocus placeholder="MAG-… / nombre / teléfono"
          className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-galia-plum focus:outline-none" />
      </label>
      {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
      {searching && <p className="mt-2 text-sm text-gray-500">Buscando…</p>}
      {!searching && q.trim().length >= 2 && results.length === 0 && !error && (
        <p className="mt-2 text-sm text-gray-500">No hay reservas confirmadas sin aplicar con ese dato.</p>
      )}
      <ul className="mt-3 divide-y">
        {results.map((r) => (
          <li key={r.id} className="flex items-center justify-between gap-2 py-2 text-sm">
            <span>
              <strong>{r.name}</strong> · {r.slot} · {r.guests_count} comensales<br />
              <span className="font-mono">{r.code}</span> · seña {formatMoney(r.deposit)}
            </span>
            <button type="button" className={btn('primary', 'min-h-[40px]')} disabled={busy || r.deposit > sale.balance}
              onClick={() => onApply(r.id)}>Aplicar</button>
          </li>
        ))}
      </ul>
    </Modal>
  )
}
