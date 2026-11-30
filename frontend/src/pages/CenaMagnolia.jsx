import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { UtensilsCrossed } from 'lucide-react'
import dinnerService from '../services/dinnerService'
import { dinnerKeys } from '../components/dinner/dinnerUtils'
import SummaryTab from '../components/dinner/SummaryTab'
import KitchenTab from '../components/dinner/KitchenTab'
import ReservationsTab from '../components/dinner/ReservationsTab'
import MenuTab from '../components/dinner/MenuTab'

const TABS = [
  ['summary', 'Resumen', SummaryTab],
  ['kitchen', 'Cocina', KitchenTab],
  ['reservations', 'Reservas', ReservationsTab],
  ['menu', 'Menú', MenuTab],
]

export default function CenaMagnolia() {
  const [tab, setTab] = useState('summary')
  const { data: event, isLoading } = useQuery({ queryKey: dinnerKeys.event, queryFn: dinnerService.getEvent })
  const Current = TABS.find(([key]) => key === tab)[2]
  return (
    <div className="space-y-4 p-4 md:p-6">
      <h1 className="flex items-center gap-2 text-2xl font-bold text-galia-plum"><UtensilsCrossed /> Cena Magnolia</h1>
      <div className="flex flex-wrap gap-2" role="tablist">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key}
            className={`min-h-[40px] rounded-full px-4 text-sm font-medium ${tab === key ? 'bg-galia-plum text-galia-cream' : 'border border-gray-300 bg-white'}`}
            onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      <div className="rounded-xl bg-white p-4 shadow-sm">
        {isLoading && <p className="text-sm text-gray-500">Cargando…</p>}
        {event && <Current event={event} />}
      </div>
    </div>
  )
}
