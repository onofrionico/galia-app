import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import dinnerService from '../../services/dinnerService'
import { formatMoney } from '../../pos/utils/money'
import { ErrorText, button, input } from '../loyalty/shared'
import { STATUS_LABEL, STATUS_STYLE, dinnerKeys, guestNotes, statusLabel, useDinnerMutation } from './dinnerUtils'

function Reservation({ row }) {
  const [open, setOpen] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [reason, setReason] = useState('')
  const cancel = useDinnerMutation(() => dinnerService.cancelReservation(row.id, reason))
  const resend = useDinnerMutation(() => dinnerService.resendEmail(row.id))
  const alert = row.status === 'pagada_sin_lugar' || row.wrong_amount
  return (
    <li className={`py-3 ${alert ? 'bg-red-50' : ''}`}>
      <button type="button" className="flex w-full flex-wrap items-center justify-between gap-2 text-left" onClick={() => setOpen(!open)}>
        <span>
          <strong>{row.name}</strong> · {row.slot} · {row.guests_count} comensales · <span className="font-mono">{row.code}</span>
        </span>
        <span className="flex items-center gap-2 text-sm">
          {row.wrong_amount && <span className="rounded bg-red-100 px-2 py-0.5 text-red-800">Pago con monto distinto</span>}
          <span className={`rounded px-2 py-0.5 ${STATUS_STYLE[row.status] ?? ''}`}>{statusLabel(row.status)}</span>
        </span>
      </button>
      {open && (
        <div className="mt-2 space-y-2 text-sm">
          <p>{row.email} · {row.phone}</p>
          <p>
            Total {formatMoney(row.total)} · Seña {formatMoney(row.deposit)}
            {row.paid_amount !== null && ` (pagado ${formatMoney(row.paid_amount)})`} · Saldo {formatMoney(row.balance)}
            {row.applied_sale_number && ` · Seña aplicada en la venta #${row.applied_sale_number}`}
          </p>
          <ul className="list-disc pl-5">
            {row.guests.map((g) => (
              <li key={g.position}>Comensal {g.position}: {g.starter} · {g.main}{guestNotes(g) && ` — ${guestNotes(g)}`}</li>
            ))}
          </ul>
          {row.status === 'confirmada' && (
            <p className={row.email_error ? 'text-red-700' : 'text-gray-500'}>
              {row.email_sent_at ? 'Mail enviado.' : `Mail sin enviar${row.email_error ? `: ${row.email_error}` : ''}.`}
            </p>
          )}
          {row.cancel_reason && <p className="text-gray-500">Cancelada: {row.cancel_reason}</p>}
          <div className="flex flex-wrap gap-2">
            {row.status === 'confirmada' && (
              <button type="button" className={button()} disabled={resend.isPending} onClick={() => resend.mutate()}>Reenviar mail</button>
            )}
            {row.status !== 'cancelada' && !row.applied_payment_id && !cancelling && (
              <button type="button" className={button()} onClick={() => setCancelling(true)}>Cancelar reserva</button>
            )}
          </div>
          {cancelling && (
            <div className="flex flex-wrap items-center gap-2">
              <input className={`${input} flex-1`} placeholder="Motivo (obligatorio)" value={reason} onChange={(e) => setReason(e.target.value)} />
              <button type="button" className={button(true)} disabled={!reason.trim() || cancel.isPending} onClick={() => cancel.mutate()}>Confirmar</button>
              <button type="button" className={button()} onClick={() => setCancelling(false)}>Volver</button>
            </div>
          )}
          {cancelling && row.paid_amount !== null && (
            <p className="text-gray-500">La devolución de la seña se hace a mano en Mercado Pago.</p>
          )}
          <ErrorText>{cancel.errorText || resend.errorText}</ErrorText>
        </div>
      )}
    </li>
  )
}

export default function ReservationsTab({ event }) {
  const [status, setStatus] = useState('')
  const [slotId, setSlotId] = useState('')
  const filters = { ...(status ? { status } : {}), ...(slotId ? { slot_id: slotId } : {}) }
  const { data: rows = [], isLoading } = useQuery({ queryKey: dinnerKeys.reservations(filters), queryFn: () => dinnerService.listReservations(filters) })
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <select className={input} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Estado">
          <option value="">Todos los estados</option>
          {Object.entries(STATUS_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <select className={input} value={slotId} onChange={(e) => setSlotId(e.target.value)} aria-label="Horario">
          <option value="">Todos los horarios</option>
          {event.summary.by_slot.map((slot) => <option key={slot.id} value={slot.id}>{slot.label}</option>)}
        </select>
      </div>
      {isLoading && <p className="text-sm text-gray-500">Cargando…</p>}
      {!isLoading && rows.length === 0 && <p className="text-sm text-gray-500">No hay reservas.</p>}
      <ul className="divide-y">{rows.map((row) => <Reservation key={row.id} row={row} />)}</ul>
    </div>
  )
}
