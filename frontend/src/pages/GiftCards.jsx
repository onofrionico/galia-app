import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Gift } from 'lucide-react'
import BatchDetail from '../components/giftcards/BatchDetail'
import BatchForm from '../components/giftcards/BatchForm'
import GiftCardTotals from '../components/giftcards/GiftCardTotals'
import giftCardService from '../services/giftCardService'
import { formatMoney } from '../pos/utils/money'
import { ErrorText, button, input } from '../components/loyalty/shared'
import { errorMessage } from '../pos/utils/errors'
import { GIFT_STATUS_LABEL, giftCardKeys } from '../components/giftcards/giftCardUtils'

// Busca una tarjeta por código (la que trae el cliente) y abre su tanda marcándola.
function CodeSearch({ onFound }) {
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [found, setFound] = useState(null)
  const search = async (e) => {
    e.preventDefault()
    setError('')
    setFound(null)
    try {
      setFound(await giftCardService.lookup(code))
    } catch (err) {
      setError(errorMessage(err))
    }
  }
  return (
    <form onSubmit={search} className="flex flex-wrap items-center gap-2">
      <input className={`${input} w-56 font-mono`} placeholder="GIFT-XXXXX-XXXXX" value={code} onChange={(e) => setCode(e.target.value)} required />
      <button type="submit" className={button()}>Buscar</button>
      {found && (
        <button type="button" className="text-sm underline" onClick={() => onFound(found)}>
          {found.code} · {GIFT_STATUS_LABEL[found.status]}{found.initial_amount !== null ? ` · saldo ${formatMoney(found.balance)}` : ''} · ver
        </button>
      )}
      <ErrorText>{error}</ErrorText>
    </form>
  )
}

export default function GiftCards() {
  const [selected, setSelected] = useState(null)
  const [highlight, setHighlight] = useState(null)
  const [creating, setCreating] = useState(false)
  const { data: batches = [], isLoading } = useQuery({ queryKey: giftCardKeys.batches, queryFn: giftCardService.listBatches })
  const { data: totals } = useQuery({ queryKey: giftCardKeys.summary, queryFn: giftCardService.summary })

  return (
    <div className="space-y-4 p-4 md:p-6">
      <h1 className="flex items-center gap-2 text-2xl font-bold text-galia-plum"><Gift /> Gift cards</h1>
      <div className="rounded-xl bg-white p-4 shadow-sm">
        {selected ? (
          <BatchDetail batchId={selected} highlightId={highlight} onBack={() => { setSelected(null); setHighlight(null) }} />
        ) : creating ? (
          <BatchForm onCreated={(batch) => { setCreating(false); setSelected(batch.id) }} onCancel={() => setCreating(false)} />
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <button type="button" className={button(true)} onClick={() => setCreating(true)}>Nueva tanda</button>
              <CodeSearch onFound={(card) => { setHighlight(card.id); setSelected(card.batch_id) }} />
            </div>
            {totals && totals.issued > 0 && <GiftCardTotals totals={totals} title="Todas las tandas" />}
            {isLoading && <p className="text-sm text-gray-500">Cargando…</p>}
            {!isLoading && batches.length === 0 && <p className="text-sm text-gray-500">Todavía no hay tandas.</p>}
            {batches.length > 0 && (
              <table className="w-full text-sm">
                <thead><tr className="text-left text-gray-500">
                  <th className="py-1">Tanda</th><th>Emitidas</th><th>Sin habilitar</th><th>Con saldo</th><th>Vendido</th><th>Canjeado</th><th>Saldo pendiente</th>
                </tr></thead>
                <tbody>
                  {batches.map((b) => (
                    <tr key={b.id} className="cursor-pointer border-t hover:bg-gray-50" onClick={() => setSelected(b.id)}>
                      <td className="py-2 font-medium">{b.name}</td>
                      <td>{b.issued}</td>
                      <td>{b.inactive}</td>
                      <td>{b.active}</td>
                      <td>{formatMoney(b.loaded_total)}</td>
                      <td>{formatMoney(b.redeemed_total)}</td>
                      <td>{formatMoney(b.outstanding)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
