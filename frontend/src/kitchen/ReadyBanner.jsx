import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'
import { readyForWaiter } from './kitchen'
import { useKitchenReady } from './useKitchenReady'

// Camarero: aviso arriba con lo listo de mis mesas (o de todas). Vibra cuando aparece algo mío.
export default function ReadyBanner() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [all, setAll] = useState(false)
  const { data } = useKitchenReady({
    onFresh: (fresh) => {
      if (readyForWaiter(fresh, user?.id).length) navigator.vibrate?.([200, 100, 200])
    },
  })
  const tickets = readyForWaiter(data?.tickets ?? [], user?.id, all)
  const others = (data?.tickets?.length ?? 0) - readyForWaiter(data?.tickets ?? [], user?.id).length
  if (!tickets.length && !others) return null

  return (
    <div className="flex items-center gap-2 overflow-x-auto bg-emerald-600 px-3 py-2 text-white">
      <span className="shrink-0 text-sm font-semibold">Para retirar</span>
      {tickets.map((t) => (
        <button key={`${t.id}:${t.sale.id}`} type="button" onClick={() => navigate(`/camarero/venta/${t.sale.id}`)}
          className="min-h-[40px] shrink-0 rounded-full bg-white px-3 text-sm font-semibold text-emerald-800">
          {t.sale.place} · {t.station}
        </button>
      ))}
      {others > 0 && (
        <button type="button" onClick={() => setAll((v) => !v)} className="ml-auto shrink-0 text-xs underline">
          {all ? 'Solo mis mesas' : `Ver todas (${others} de otros)`}
        </button>
      )}
    </div>
  )
}
