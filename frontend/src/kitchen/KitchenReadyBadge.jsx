import { useState } from 'react'
import { ChefHat } from 'lucide-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { posKeys } from '@/pos/hooks/keys'
import { useToast } from '@/pos/ui/Toasts'
import { errorMessage } from '@/pos/utils/errors'
import { elapsedLabel } from '@/pos/utils/time'
import { kitchenApi, kitchenKeys } from './kitchenApi'
import { useKitchenReady } from './useKitchenReady'

// Caja: lo listo para retirar de todas las estaciones (mostrador y PedidosYa lo entrega la caja) y las
// pantallas de cocina sin conexión. Solo aparece si hay alguna estación con pantalla.
export default function KitchenReadyBadge() {
  const [open, setOpen] = useState(false)
  const toast = useToast()
  const queryClient = useQueryClient()
  const { data } = useKitchenReady()
  const deliver = useMutation({
    mutationFn: kitchenApi.deliverTicket,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: kitchenKeys.ready })
      queryClient.invalidateQueries({ queryKey: posKeys.sales })
      queryClient.invalidateQueries({ queryKey: posKeys.floors })
    },
    onError: (error) => toast.error(errorMessage(error)),
  })
  const tickets = data?.tickets ?? []
  const offline = data?.offline_stations ?? []
  if (!data || (tickets.length === 0 && offline.length === 0)) return null
  const tone = offline.length ? 'bg-red-600 text-white' : 'bg-emerald-500 text-white'

  return (
    <div className="relative">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        className={`flex min-h-[40px] items-center gap-1 rounded-full px-3 text-xs font-medium ${tone}`}>
        <ChefHat size={14} /> Para retirar{tickets.length ? ` · ${tickets.length}` : ''}
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-2 w-96 max-w-[90vw] rounded-xl bg-white p-3 text-sm text-gray-800 shadow-xl">
          {offline.length > 0 && (
            <p className="mb-2 rounded bg-red-50 p-2 text-red-800">
              Sin pantalla conectada: {offline.map((s) => s.name).join(', ')}. Revisá la tablet o activá la impresora de esa estación.
            </p>
          )}
          <ul className="divide-y">
            {tickets.map((t) => (
              <li key={`${t.id}:${t.sale.id}`} className="py-2">
                <p className="font-semibold">{t.sale.place} · {t.station} · lista hace {elapsedLabel(t.ready_at)}</p>
                <p className="text-gray-600">{t.items.map((i) => `${i.quantity}× ${i.text}`).join(', ')}</p>
                <button type="button" disabled={deliver.isPending} onClick={() => deliver.mutate(t.id)}
                  className="mt-1 text-galia-plum underline">Entregado</button>
              </li>
            ))}
            {tickets.length === 0 && <li className="py-2 text-gray-500">No hay nada listo para retirar.</li>}
          </ul>
        </div>
      )}
    </div>
  )
}
