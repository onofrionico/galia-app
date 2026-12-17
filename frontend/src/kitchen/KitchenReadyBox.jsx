import { useQueryClient } from '@tanstack/react-query'
import { posKeys } from '@/pos/hooks/keys'
import { useSaleMutation } from '@/pos/hooks/useSaleMutation'
import { kitchenApi, kitchenKeys } from './kitchenApi'

// En la venta (caja y camarero): lo que la cocina marcó listo y falta llevar, con "Entregado".
export default function KitchenReadyBox({ sale }) {
  const queryClient = useQueryClient()
  const { run, busy } = useSaleMutation()
  const ready = (sale.items ?? []).filter((item) => item.kitchen_state === 'ready')
  if (ready.length === 0) return null

  const deliver = async () => {
    const result = await run(sale.id, () => kitchenApi.deliverSale(sale.id))
    if (result) {
      queryClient.invalidateQueries({ queryKey: posKeys.sale(sale.id) })
      queryClient.invalidateQueries({ queryKey: kitchenKeys.ready })
    }
  }

  return (
    <div className="m-3 rounded-xl border-2 border-emerald-500 bg-emerald-50 p-3">
      <p className="font-semibold text-emerald-900">Para retirar</p>
      <ul className="my-1 text-sm text-emerald-900">
        {ready.map((item) => (
          <li key={item.id}>
            {Number(item.quantity)}× {item.product_name}
            {item.modifiers?.length ? ` (${item.modifiers.map((m) => m.option_name).join(', ')})` : ''}
          </li>
        ))}
      </ul>
      <button type="button" disabled={busy} onClick={deliver}
        className="mt-1 min-h-[44px] w-full rounded-lg bg-emerald-600 font-semibold text-white disabled:opacity-60">
        Entregado
      </button>
    </div>
  )
}
