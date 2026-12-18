import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { UtensilsCrossed } from 'lucide-react'
import dinnerService from '../services/dinnerService'
import { dinnerKeys, editionLabel, useDinnerMutation } from '../components/dinner/dinnerUtils'
import { ErrorText, button, input } from '../components/loyalty/shared'
import SummaryTab from '../components/dinner/SummaryTab'
import KitchenTab from '../components/dinner/KitchenTab'
import ReservationsTab from '../components/dinner/ReservationsTab'
import MenuTab from '../components/dinner/MenuTab'
import CashTab from '../components/dinner/CashTab'

const TABS = [
  ['summary', 'Resumen', SummaryTab],
  ['kitchen', 'Cocina', KitchenTab],
  ['reservations', 'Reservas', ReservationsTab],
  ['menu', 'Menú', MenuTab],
  ['cash', 'Caja', CashTab],
]

function NewEdition({ onCreated }) {
  const [open, setOpen] = useState(false)
  const [date, setDate] = useState('')
  const create = useDinnerMutation(() => dinnerService.createEdition(date))
  if (!open) return <button type="button" className={button()} onClick={() => setOpen(true)}>Nueva fecha</button>
  return (
    <div className="flex flex-wrap items-center gap-2">
      <input type="date" className={input} value={date} onChange={(e) => setDate(e.target.value)} aria-label="Fecha de la nueva cena" />
      <button type="button" className={button(true)} disabled={!date || create.isPending}
        onClick={() => create.mutate(undefined, { onSuccess: (event) => { setOpen(false); setDate(''); onCreated(event.slug) } })}>
        Crear
      </button>
      <button type="button" className={button()} onClick={() => setOpen(false)}>Cancelar</button>
      <ErrorText>{create.errorText}</ErrorText>
    </div>
  )
}

export default function CenaMagnolia() {
  const [tab, setTab] = useState('summary')
  const [picked, setPicked] = useState(null)
  const { data: editions = [] } = useQuery({ queryKey: dinnerKeys.editions, queryFn: dinnerService.listEditions })
  const slug = picked ?? editions.find((e) => e.is_current)?.slug
  const { data: event, isLoading } = useQuery({
    queryKey: dinnerKeys.event(slug), queryFn: () => dinnerService.getEvent(slug), enabled: Boolean(slug),
  })
  const Current = TABS.find(([key]) => key === tab)[2]
  return (
    <div className="space-y-4 p-4 md:p-6">
      <h1 className="flex items-center gap-2 text-2xl font-bold text-galia-plum"><UtensilsCrossed /> Eventos</h1>
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm font-medium" htmlFor="dinner-edition">Fecha</label>
        <select id="dinner-edition" className={input} value={slug ?? ''} onChange={(e) => setPicked(e.target.value)}>
          {editions.map((edition) => <option key={edition.slug} value={edition.slug}>{editionLabel(edition)}</option>)}
        </select>
        <NewEdition onCreated={setPicked} />
      </div>
      <div className="flex flex-wrap gap-2" role="tablist">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key}
            className={`min-h-[40px] rounded-full px-4 text-sm font-medium ${tab === key ? 'bg-galia-plum text-galia-cream' : 'border border-gray-300 bg-white'}`}
            onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      <div className="rounded-xl bg-white p-4 shadow-sm">
        {(isLoading || !slug) && <p className="text-sm text-gray-500">Cargando…</p>}
        {/* key: al cambiar de fecha se reinician los filtros de horario y estado de cada pestaña */}
        {event && <Current key={event.slug} event={event} />}
      </div>
    </div>
  )
}
