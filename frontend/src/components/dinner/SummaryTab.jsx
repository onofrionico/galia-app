import { formatMoney } from '../../pos/utils/money'
import { ErrorText, button } from '../loyalty/shared'
import dinnerService from '../../services/dinnerService'
import { useDinnerMutation } from './dinnerUtils'

function Counter({ label, value }) {
  return (
    <div className="rounded-lg border p-3 text-center">
      <p className="text-2xl font-bold text-galia-plum">{value}</p>
      <p className="text-xs text-gray-500">{label}</p>
    </div>
  )
}

export default function SummaryTab({ event }) {
  const toggle = useDinnerMutation((open) => dinnerService.updateEvent(event.slug, { reservations_open: open }))
  const { summary } = event
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3">
        <div>
          <p className="font-medium">{event.is_open ? 'Reservas abiertas' : 'Reservas cerradas'}</p>
          <p className="text-sm text-gray-500">
            {event.is_open ? 'La landing /magnolia acepta reservas.' : 'La landing muestra "Próximamente".'}
          </p>
        </div>
        <button type="button" className={button(!event.reservations_open)} disabled={toggle.isPending}
          onClick={() => toggle.mutate(!event.reservations_open)}>
          {event.reservations_open ? 'Cerrar reservas' : 'Abrir reservas'}
        </button>
      </div>
      <ErrorText>{toggle.errorText}</ErrorText>
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <Counter label="Lugares confirmados" value={summary.confirmed_seats} />
        <Counter label="Apartados pagando" value={summary.held_seats} />
        <Counter label={`Libres de ${summary.total_capacity}`} value={summary.free_seats} />
        <Counter label="Señas cobradas" value={formatMoney(summary.deposits_paid)} />
      </div>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-gray-500"><th className="py-1">Horario</th><th>Confirmados</th><th>Apartados</th><th>Libres</th><th>Cupo</th></tr></thead>
        <tbody>
          {summary.by_slot.map((slot) => (
            <tr key={slot.id} className="border-t">
              <td className="py-2 font-medium">{slot.label}</td>
              <td>{slot.confirmed}</td>
              <td>{slot.held}</td>
              <td>{slot.free}</td>
              <td>{slot.capacity}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
