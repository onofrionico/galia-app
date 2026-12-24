import { useState } from 'react'
import { posApi } from '../api/posApi'
import { useLookup } from '../hooks/usePosQueries'
import { useSaleMutation } from '../hooks/useSaleMutation'
import Modal from '../ui/Modal'
import { btn } from '../ui/buttons'
import { useToast } from '../ui/Toasts'
import { formatMoney } from '../utils/money'
import { lockedReason, targetMethods } from '../utils/paymentMethodChange'

// Corrige el medio de pago de una venta cerrada sin reabrirla. Queda en el historial de la venta.
export default function ChangePaymentMethodModal({ sale, onClose }) {
  const { data: methods = [] } = useLookup('payment-methods')
  const { run, busy } = useSaleMutation()
  const toast = useToast()
  const payments = (sale.payments ?? []).filter((p) => p.is_active)
  const [choice, setChoice] = useState({})

  const save = async (payment) => {
    const methodId = choice[payment.id]
    if (!methodId) return
    const updated = await run(sale.id, () => posApi.changePaymentMethod(payment.id, methodId))
    if (updated) {
      toast.success('Medio de pago cambiado')
      onClose()
    }
  }

  const footer = (
    <div className="flex justify-end">
      <button type="button" className={btn('secondary')} onClick={onClose}>Volver</button>
    </div>
  )

  return (
    <Modal title="Cambiar medio de pago" onClose={onClose} size="sm" footer={footer}>
      <p className="mb-3 text-sm text-gray-600">
        La venta sigue cerrada con el mismo total. El cambio entra en la caja abierta y queda en el historial.
      </p>
      {payments.length === 0 && <p className="text-sm text-gray-500">La venta no tiene pagos.</p>}
      <ul className="space-y-3">
        {payments.map((payment) => {
          const locked = lockedReason(payment, methods)
          const options = targetMethods(payment, methods)
          return (
            <li key={payment.id} className="rounded-lg border px-3 py-2">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">{payment.method_name}</span>
                <span>{formatMoney(payment.amount)}</span>
              </div>
              {locked ? (
                <p className="mt-1 text-xs text-gray-500">{locked}: no se cambia de medio.</p>
              ) : (
                <div className="mt-2 flex gap-2">
                  <select aria-label={`Nuevo medio para ${payment.method_name}`}
                    className="min-w-0 flex-1 rounded-lg border border-gray-300 px-2 py-2 text-sm"
                    value={choice[payment.id] ?? ''}
                    onChange={(e) => setChoice((prev) => ({ ...prev, [payment.id]: Number(e.target.value) || null }))}>
                    <option value="">Pasar a…</option>
                    {options.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
                  </select>
                  <button type="button" className={btn('primary')} disabled={busy || !choice[payment.id]}
                    onClick={() => save(payment)}>
                    Cambiar
                  </button>
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </Modal>
  )
}
