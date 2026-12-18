import { Fragment, useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Printer } from 'lucide-react'
import giftCardService from '../../services/giftCardService'
import { formatMoney } from '../../pos/utils/money'
import { ErrorText, button, input } from '../loyalty/shared'
import { formatExpiry } from '../vouchers/voucherUtils'
import ActivateForm from './ActivateForm'
import CardMovements from './CardMovements'
import GiftCardInvoiceModal from './GiftCardInvoiceModal'
import PrintSheet from './PrintSheet'
import {
  GIFT_STATUS_LABEL, GIFT_STATUS_STYLE, INVOICE_STATE_LABEL, giftCardKeys, printableKey, useGiftCardMutation,
} from './giftCardUtils'

function Counter({ label, value }) {
  return <div className="rounded-lg border p-2 text-center"><p className="text-xl font-bold">{value}</p><p className="text-xs text-gray-500">{label}</p></div>
}

export default function BatchDetail({ batchId, onBack, highlightId }) {
  const { data: batch } = useQuery({ queryKey: giftCardKeys.batch(batchId), queryFn: () => giftCardService.getBatch(batchId) })
  const [activating, setActivating] = useState(null)
  const [history, setHistory] = useState(null)
  const [voiding, setVoiding] = useState(null)
  const [reason, setReason] = useState('')
  const [preview, setPreview] = useState(false)
  const [readyKey, setReadyKey] = useState(null)
  const [wantPrint, setWantPrint] = useState(false)
  const [withBack, setWithBack] = useState(true)
  const [invoicing, setInvoicing] = useState(null)
  const voidCard = useGiftCardMutation(({ id, text }) => giftCardService.voidCard(id, text))
  const key = batch ? printableKey(batch, withBack) : ''

  useEffect(() => {
    if (wantPrint && key && readyKey === key) {
      setWantPrint(false)
      window.print()
    }
  }, [wantPrint, readyKey, key])

  if (!batch) return <p className="text-sm text-gray-500">Cargando…</p>

  const print = () => { setPreview(true); setWantPrint(true) }
  const open = (id, setter, current) => { setActivating(null); setHistory(null); setVoiding(null); setter(current === id ? null : id) }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={button()} onClick={onBack}><ArrowLeft size={16} /> Tandas</button>
        <h2 className="text-lg font-semibold">{batch.name}</h2>
        <label className="ml-auto flex items-center gap-1 text-sm">
          <input type="checkbox" checked={withBack} onChange={(e) => setWithBack(e.target.checked)} /> Imprimir dorso (doble cara)
        </label>
        <button type="button" className={button(true)} onClick={print} disabled={!key}
          title={key ? undefined : 'No hay tarjetas sin habilitar para imprimir'}><Printer size={16} /> Imprimir</button>
      </div>

      <div className="grid grid-cols-3 gap-2 md:grid-cols-6">
        <Counter label="Emitidas" value={batch.issued} />
        <Counter label="Sin habilitar" value={batch.inactive} />
        <Counter label="Con saldo" value={batch.active} />
        <Counter label="Vendido" value={formatMoney(batch.loaded_total)} />
        <Counter label="Consumido" value={formatMoney(batch.redeemed_total)} />
        <Counter label="Saldo pendiente" value={formatMoney(batch.outstanding)} />
      </div>

      <table className="w-full text-sm">
        <thead><tr className="text-left text-gray-500"><th className="py-1">Código</th><th>Estado</th><th>Cargado</th><th>Saldo</th><th>Vence</th><th>Factura</th><th /></tr></thead>
        <tbody>
          {batch.cards.map((card) => (
            <Fragment key={card.id}>
              <tr className={`border-t ${highlightId === card.id ? 'bg-amber-50' : ''}`}>
                <td className="py-2 font-mono">{card.code}</td>
                <td><span className={`rounded-full px-2 py-0.5 text-xs font-medium ${GIFT_STATUS_STYLE[card.status]}`}>{GIFT_STATUS_LABEL[card.status]}</span>
                  {card.void_reason ? <span className="ml-2 text-xs text-gray-500">{card.void_reason}</span> : null}
                  {card.note ? <span className="ml-2 text-xs text-gray-500">{card.note}</span> : null}</td>
                <td>{card.initial_amount !== null
                  ? <>{formatMoney(card.initial_amount)} <span className="text-xs text-gray-500">({card.payment_method})</span></>
                  : '—'}</td>
                <td>{card.initial_amount !== null ? formatMoney(card.balance) : '—'}</td>
                <td>{card.expires_at ? formatExpiry(card.expires_at) : '—'}</td>
                <td className="text-xs">{card.invoice_label ?? INVOICE_STATE_LABEL[card.invoice_state]}</td>
                <td className="space-x-3 text-right">
                  {card.status === 'inactive' && (
                    <button type="button" className="font-medium text-galia-plum underline" onClick={() => open(card.id, setActivating, activating)}>Habilitar</button>
                  )}
                  {card.invoice_state === 'to_invoice' && card.status !== 'voided' && (
                    <button type="button" className="font-medium text-galia-plum underline" onClick={() => setInvoicing(card.id)}>Facturar</button>
                  )}
                  {card.initial_amount !== null && (
                    <button type="button" className="underline" onClick={() => open(card.id, setHistory, history)}>Movimientos</button>
                  )}
                  {card.status !== 'voided' && (
                    <button type="button" className="text-red-700 underline" onClick={() => { open(card.id, setVoiding, voiding); setReason('') }}>Anular</button>
                  )}
                </td>
              </tr>
              {activating === card.id && (
                <tr><td colSpan={7} className="pb-3"><ActivateForm card={card} onCancel={() => setActivating(null)}
                  onDone={(sold) => { setActivating(null); if (sold?.invoice_state === 'to_invoice') setInvoicing(sold.id) }} /></td></tr>
              )}
              {history === card.id && (
                <tr><td colSpan={7} className="pb-3"><CardMovements cardId={card.id} /></td></tr>
              )}
              {voiding === card.id && (
                <tr><td colSpan={7} className="pb-3">
                  <form className="flex flex-wrap items-center gap-2"
                    onSubmit={(e) => { e.preventDefault(); voidCard.mutate({ id: card.id, text: reason }, { onSuccess: () => setVoiding(null) }) }}>
                    <span className="text-sm">Anular {card.code}{card.balance > 0 ? ` (pierde ${formatMoney(card.balance)} de saldo)` : ''}</span>
                    <input className={`${input} w-56`} placeholder="Motivo" value={reason} onChange={(e) => setReason(e.target.value)} required autoFocus />
                    <button type="submit" className={button(true)} disabled={voidCard.isPending}>Anular</button>
                    <button type="button" className={button()} onClick={() => setVoiding(null)}>No</button>
                  </form>
                </td></tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
      <ErrorText>{voidCard.errorText}</ErrorText>
      {invoicing && <GiftCardInvoiceModal cardId={invoicing} onClose={() => setInvoicing(null)} />}

      {preview && (
        <section>
          <h3 className="mb-2 font-semibold">Vista previa de impresión</h3>
          <div className="overflow-x-auto rounded-lg border bg-gray-100 p-2">
            <div className="mx-auto w-[194mm]"><PrintSheet batch={batch} onReady={setReadyKey} withBack={withBack} /></div>
          </div>
        </section>
      )}
    </div>
  )
}
