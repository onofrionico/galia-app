import { useState } from 'react'
import giftCardService from '../../services/giftCardService'
import { ErrorText, button, input } from '../loyalty/shared'
import { useGiftCardMutation } from './giftCardUtils'

const EMPTY = { name: '', quantity: '', terms: '' }

// Emite una tanda de gift cards sin monto: cada una queda sin habilitar hasta que se vende y se le carga el saldo.
export default function BatchForm({ onCreated, onCancel }) {
  const [form, setForm] = useState(EMPTY)
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const create = useGiftCardMutation(() => giftCardService.createBatch({
    name: form.name,
    quantity: Number(form.quantity),
    terms: form.terms,
  }))

  const submit = (e) => {
    e.preventDefault()
    create.mutate(undefined, { onSuccess: (batch) => onCreated(batch) })
  }

  return (
    <form onSubmit={submit} className="grid gap-3 rounded-lg border p-4 md:grid-cols-2">
      <label className="flex flex-col gap-1 text-sm">Nombre de la tanda
        <input className={input} value={form.name} onChange={set('name')} maxLength={100} placeholder="Navidad 2026" required />
      </label>
      <label className="flex flex-col gap-1 text-sm">Cantidad de tarjetas
        <input className={input} type="number" min="1" max="500" value={form.quantity} onChange={set('quantity')} required />
      </label>
      <label className="flex flex-col gap-1 text-sm md:col-span-2">Condiciones (se imprimen en la tarjeta)
        <textarea className={`${input} py-2`} rows={3} value={form.terms} onChange={set('terms')} maxLength={2000}
          placeholder="Válida para consumo en el local. No se entrega vuelto." />
      </label>
      <p className="text-xs text-gray-500 md:col-span-2">Las tarjetas se emiten sin monto y quedan deshabilitadas. El monto se carga cuando
        la vendés, desde el detalle de la tanda.</p>
      <div className="flex items-center gap-2 md:col-span-2">
        <button type="submit" className={button(true)} disabled={create.isPending}>Emitir tarjetas</button>
        <button type="button" className={button()} onClick={onCancel}>Cancelar</button>
      </div>
      <ErrorText>{create.errorText}</ErrorText>
    </form>
  )
}
