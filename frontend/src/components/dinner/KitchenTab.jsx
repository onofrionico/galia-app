import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import dinnerService from '../../services/dinnerService'
import { input } from '../loyalty/shared'
import { dinnerKeys } from './dinnerUtils'

function Counts({ title, rows }) {
  return (
    <div className="rounded-lg border p-3">
      <h3 className="mb-2 font-semibold">{title}</h3>
      {rows.length === 0 && <p className="text-sm text-gray-500">Nada todavía.</p>}
      <ul className="space-y-1 text-sm">
        {rows.map((row) => (
          <li key={row.name} className="flex justify-between gap-2"><span>{row.name}</span><strong>{row.count}</strong></li>
        ))}
      </ul>
    </div>
  )
}

export default function KitchenTab({ event }) {
  const [slotId, setSlotId] = useState('')
  const { data } = useQuery({ queryKey: dinnerKeys.kitchen(event.slug, slotId), queryFn: () => dinnerService.kitchen(event.slug, slotId) })
  return (
    <div className="space-y-4">
      <label className="flex items-center gap-2 text-sm">Horario
        <select className={input} value={slotId} onChange={(e) => setSlotId(e.target.value)}>
          <option value="">Todos</option>
          {event.summary.by_slot.map((slot) => <option key={slot.id} value={slot.id}>{slot.label}</option>)}
        </select>
      </label>
      <p className="text-sm text-gray-500">Solo reservas confirmadas.</p>
      {data && (
        <>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            {[['Comensales', data.guests], ['Maridajes', data.pairings], ['Sin TACC', data.gluten_free], ['Vegetarianos', data.vegetarian]]
              .map(([label, value]) => (
                <div key={label} className="rounded-lg border p-3 text-center">
                  <p className="text-2xl font-bold text-galia-plum">{value}</p>
                  <p className="text-xs text-gray-500">{label}</p>
                </div>
              ))}
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <Counts title="Entradas" rows={data.starters} />
            <Counts title="Principales" rows={data.mains} />
            {data.kids?.length > 0 && <Counts title="Menú infantil" rows={data.kids} />}
            {data.desserts?.length > 0 && <Counts title="Postres" rows={data.desserts} />}
          </div>
          <div className="rounded-lg border p-3">
            <h3 className="mb-2 font-semibold">Alergias</h3>
            {data.allergies.length === 0 && <p className="text-sm text-gray-500">Ninguna informada.</p>}
            <ul className="space-y-1 text-sm">
              {data.allergies.map((a) => (
                <li key={`${a.code}-${a.guest_position}`}>
                  <strong>{a.slot}</strong> · {a.name} (comensal {a.guest_position}, {a.code}): {a.text}
                </li>
              ))}
            </ul>
          </div>
        </>
      )}
    </div>
  )
}
