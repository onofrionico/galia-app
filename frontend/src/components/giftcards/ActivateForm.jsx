import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import giftCardService from '../../services/giftCardService'
import { ErrorText, button, input } from '../loyalty/shared'
import { giftCardKeys, useGiftCardMutation } from './giftCardUtils'

// Habilita una tarjeta al venderla: se le carga el monto y se registra cómo lo pagó el cliente.
export default function ActivateForm({ card, onDone, onCancel }) {
  const { data: methods = [] } = useQuery({ queryKey: giftCardKeys.saleMethods, queryFn: giftCardService.saleMethods })
  const [form, setForm] = useState({ amount: '', payment_method_id: '', expires_at: '', note: '' })
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const activate = useGiftCardMutation(() => giftCardService.activate(card.id, {
    amount: form.amount,
    payment_method_id: Number(form.payment_method_id),
    expires_at: form.expires_at || null,
    note: form.note,
  }))

  const submit = (e) => {
    e.preventDefault()
    activate.mutate(undefined, { onSuccess: (card) => onDone(card) })
  }

  return (
    <form onSubmit={submit} className="grid gap-2 rounded-lg border bg-gray-50 p-3 md:grid-cols-4">
      <p className="text-sm font-medium md:col-span-4">Habilitar <span className="font-mono">{card.code}</span></p>
      <label className="flex flex-col gap-1 text-sm">Monto a cargar ($)
        <input className={input} type="number" min="1" step="any" inputMode="decimal" value={form.amount} onChange={set('amount')} required autoFocus />
      </label>
      <label className="flex flex-col gap-1 text-sm">Cobrado con
        <select className={input} value={form.payment_method_id} onChange={set('payment_method_id')} required>
          <option value="">Elegí…</option>
          {methods.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm">Vence el (opcional)
        <input className={input} type="date" value={form.expires_at} onChange={set('expires_at')} />
      </label>
      <label className="flex flex-col gap-1 text-sm">Nota (opcional)
        <input className={input} value={form.note} onChange={set('note')} maxLength={200} placeholder="Para Juli, de parte de Sofi" />
      </label>
      <p className="text-xs text-gray-500 md:col-span-4">Si hay una caja abierta, el cobro entra como ingreso de esa caja. En efectivo
        hace falta tener la caja abierta.</p>
      <div className="flex items-center gap-2 md:col-span-4">
        <button type="submit" className={button(true)} disabled={activate.isPending}>Habilitar</button>
        <button type="button" className={button()} onClick={onCancel}>Cancelar</button>
        <ErrorText>{activate.errorText}</ErrorText>
      </div>
    </form>
  )
}
