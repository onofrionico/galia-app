import { useQuery } from '@tanstack/react-query'
import { formatMoney } from '../../pos/utils/money'
import { ErrorText, button } from '../loyalty/shared'
import dinnerService from '../../services/dinnerService'
import { dinnerKeys, useDinnerMutation } from './dinnerUtils'

function Counter({ label, value }) {
  return (
    <div className="rounded-lg border p-3 text-center">
      <p className="text-2xl font-bold text-galia-plum">{value}</p>
      <p className="text-xs text-gray-500">{label}</p>
    </div>
  )
}

// Invitación a Mis cafecitos: una vez por mail, solo a reservas confirmadas que todavía no tienen cuenta.
function LoyaltyInvites({ slug }) {
  const { data } = useQuery({ queryKey: dinnerKeys.invites(slug), queryFn: () => dinnerService.loyaltyInvites(slug) })
  const send = useDinnerMutation(() => dinnerService.sendLoyaltyInvites(slug))
  if (!data) return null
  const result = send.data
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3">
      <div>
        <p className="font-medium">Invitar a Mis cafecitos</p>
        <p className="text-sm text-gray-500">
          {data.pending === 0 ? 'No queda nadie por invitar.' : `${data.pending} ${data.pending === 1 ? 'persona' : 'personas'} por invitar.`}
          {data.customers > 0 && ` ${data.customers} ya ${data.customers === 1 ? 'tiene' : 'tienen'} cuenta.`}
          {' '}Le llega un mail una sola vez a cada uno.
        </p>
        {result && (
          <p className={`text-sm ${result.failed ? 'text-red-700' : 'text-green-700'}`}>
            {`Se mandaron ${result.sent}.`}{result.failed > 0 && ` ${result.failed} no salieron: probá de nuevo más tarde.`}
          </p>
        )}
      </div>
      <button type="button" className={button(true)} disabled={data.pending === 0 || send.isPending} onClick={() => send.mutate()}>
        {send.isPending ? 'Mandando…' : 'Mandar invitaciones'}
      </button>
      <ErrorText>{send.errorText}</ErrorText>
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
      <LoyaltyInvites slug={event.slug} />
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
