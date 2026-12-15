import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import dinnerService from '../../services/dinnerService'
import { formatMoney } from '../../pos/utils/money'
import { ErrorText, button, input } from '../loyalty/shared'
import { STATUS_LABEL, STATUS_STYLE, dinnerKeys, guestNotes, statusLabel, useDinnerMutation } from './dinnerUtils'
import ManualReservation from './ManualReservation'

// Estados en los que el admin puede pasar la reserva a otro horario (el backend valida el cupo).
const MOVABLE = ['confirmada', 'pendiente', 'pagada_sin_lugar']

function ChangeSlot({ row, slots, onDone }) {
  const [slotId, setSlotId] = useState('')
  const [notify, setNotify] = useState(true)
  const confirmed = row.status === 'confirmada'
  const change = useDinnerMutation(() => dinnerService.changeSlot(row.id, Number(slotId), confirmed ? notify : undefined))
  const others = slots.filter((s) => s.id !== row.slot_id)
  return (
    <div className="space-y-2 rounded border p-2">
      <div className="flex flex-wrap items-center gap-2">
        <select className={input} value={slotId} onChange={(e) => setSlotId(e.target.value)} aria-label="Horario nuevo">
          <option value="">Elegí el horario nuevo</option>
          {others.map((s) => (
            <option key={s.id} value={s.id}>{s.label} · {s.free} {s.free === 1 ? 'lugar libre' : 'lugares libres'}</option>
          ))}
        </select>
        <button type="button" className={button(true)} disabled={!slotId || change.isPending} onClick={() => change.mutate(undefined, { onSuccess: onDone })}>Cambiar horario</button>
        <button type="button" className={button()} onClick={onDone}>Volver</button>
      </div>
      {confirmed && (
        <label className="flex items-center gap-1"><input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} /> Avisarle al cliente por mail</label>
      )}
      {row.status === 'pagada_sin_lugar' && <p className="text-gray-500">Si entra en el horario nuevo, queda confirmada y le llega el mail de confirmación.</p>}
      <ErrorText>{change.errorText}</ErrorText>
    </div>
  )
}

function Reservation({ row, slots }) {
  const [open, setOpen] = useState(false)
  const [moving, setMoving] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [reason, setReason] = useState('')
  const [refund, setRefund] = useState(null)
  const paid = row.paid_amount !== null
  const cancel = useDinnerMutation(() => dinnerService.cancelReservation(row.id, reason, paid ? refund : undefined))
  const resend = useDinnerMutation(() => dinnerService.resendEmail(row.id))
  const alert = row.status === 'pagada_sin_lugar' || row.wrong_amount
  return (
    <li className={`py-3 ${alert ? 'bg-red-50' : ''}`}>
      <button type="button" className="flex w-full flex-wrap items-center justify-between gap-2 text-left" onClick={() => setOpen(!open)}>
        <span>
          <strong>{row.name}</strong> · {row.slot} · {row.guests_count} comensales · <span className="font-mono">{row.code}</span>
        </span>
        <span className="flex items-center gap-2 text-sm">
          {row.source === 'manual' && <span className="rounded bg-blue-100 px-2 py-0.5 text-blue-800">Cargada a mano</span>}
          {row.wrong_amount && <span className="rounded bg-red-100 px-2 py-0.5 text-red-800">Pago con monto distinto</span>}
          <span className={`rounded px-2 py-0.5 ${STATUS_STYLE[row.status] ?? ''}`}>{statusLabel(row.status)}</span>
        </span>
      </button>
      {open && (
        <div className="mt-2 space-y-2 text-sm">
          <p>{row.email ?? 'Sin mail'} · {row.phone ?? 'Sin teléfono'}</p>
          {row.source === 'manual' && (
            <p className="text-gray-500">Cargada a mano{row.created_by && ` por ${row.created_by}`}{row.notes && ` · ${row.notes}`}</p>
          )}
          {row.init_point && (
            <p className="break-all text-gray-500">Link de pago de la seña: <a className="underline" href={row.init_point} target="_blank" rel="noreferrer">{row.init_point}</a></p>
          )}
          <p>
            Total {formatMoney(row.total)} · {row.deposit > 0 ? `Seña ${formatMoney(row.deposit)}` : 'Sin seña'}
            {row.paid_amount !== null && ` (pagado ${formatMoney(row.paid_amount)})`} · Saldo {formatMoney(row.balance)}
            {row.applied_sale_number && ` · Seña aplicada en la venta #${row.applied_sale_number}`}
          </p>
          <ul className="list-disc pl-5">
            {row.guests.map((g) => (
              <li key={g.position}>Comensal {g.position}: {g.starter} · {g.main}{g.dessert && ` · ${g.dessert}`}{guestNotes(g) && ` — ${guestNotes(g)}`}</li>
            ))}
          </ul>
          {row.status === 'confirmada' && row.email && (
            <p className={row.email_error ? 'text-red-700' : 'text-gray-500'}>
              {row.email_sent_at ? 'Mail enviado.' : `Mail sin enviar${row.email_error ? `: ${row.email_error}` : ''}.`}
            </p>
          )}
          {row.cancel_reason && <p className="text-gray-500">Cancelada: {row.cancel_reason}</p>}
          {row.status === 'cancelada' && row.deposit_refunded !== null && (
            <p className={row.cancel_email_error ? 'text-red-700' : 'text-gray-500'}>
              {row.deposit_refunded ? 'Seña: se devuelve.' : 'Seña: sin devolución.'}{' '}
              {row.cancel_email_sent_at ? 'Mail de cancelación enviado.' : `Mail de cancelación sin enviar${row.cancel_email_error ? `: ${row.cancel_email_error}` : ''}.`}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {row.status === 'confirmada' && row.email && (
              <button type="button" className={button()} disabled={resend.isPending} onClick={() => resend.mutate()}>Reenviar mail</button>
            )}
            {MOVABLE.includes(row.status) && !moving && !cancelling && (
              <button type="button" className={button()} onClick={() => setMoving(true)}>Cambiar horario</button>
            )}
            {row.status !== 'cancelada' && !row.applied_payment_id && !cancelling && !moving && (
              <button type="button" className={button()} onClick={() => setCancelling(true)}>Cancelar reserva</button>
            )}
          </div>
          {moving && <ChangeSlot row={row} slots={slots} onDone={() => setMoving(false)} />}
          {cancelling && paid && (
            <fieldset className="flex flex-wrap items-center gap-3">
              <legend className="mb-1">¿Se devuelve la seña de {formatMoney(row.paid_amount)}? Se le avisa al cliente por mail.</legend>
              <label className="flex items-center gap-1"><input type="radio" name={`refund-${row.id}`} checked={refund === true} onChange={() => setRefund(true)} /> Sí, se devuelve</label>
              <label className="flex items-center gap-1"><input type="radio" name={`refund-${row.id}`} checked={refund === false} onChange={() => setRefund(false)} /> No se devuelve</label>
            </fieldset>
          )}
          {cancelling && (
            <div className="flex flex-wrap items-center gap-2">
              <input className={`${input} flex-1`} placeholder="Motivo (obligatorio, no se le muestra al cliente)" value={reason} onChange={(e) => setReason(e.target.value)} />
              <button type="button" className={button(true)} disabled={!reason.trim() || (paid && refund === null) || cancel.isPending} onClick={() => cancel.mutate(undefined, { onSuccess: () => setCancelling(false) })}>Confirmar</button>
              <button type="button" className={button()} onClick={() => setCancelling(false)}>Volver</button>
            </div>
          )}
          {cancelling && refund === true && (
            <p className="text-gray-500">La devolución se hace a mano en Mercado Pago: Galia solo le avisa al cliente.</p>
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
  const [adding, setAdding] = useState(false)
  const { data: rows = [], isLoading } = useQuery({ queryKey: dinnerKeys.reservations(event.slug, filters), queryFn: () => dinnerService.listReservations(event.slug, filters) })
  return (
    <div className="space-y-3">
      {adding
        ? <ManualReservation event={event} onClose={() => setAdding(false)} />
        : <button type="button" className={button(true)} onClick={() => setAdding(true)}>Nueva reserva</button>}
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
      <ul className="divide-y">{rows.map((row) => <Reservation key={row.id} row={row} slots={event.summary.by_slot} />)}</ul>
    </div>
  )
}
