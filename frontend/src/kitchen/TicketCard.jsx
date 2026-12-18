import { formatElapsed, ticketTone } from './kitchen'

const TONE_BAR = { ok: 'bg-emerald-600', warn: 'bg-amber-500 text-black', late: 'bg-red-600' }
const STATUS_RING = { new: 'ring-neutral-500', in_progress: 'ring-sky-400 ring-4', ready: 'ring-emerald-400 ring-4' }
const STATUS_LABEL = { new: 'Nueva', in_progress: 'En preparación', ready: 'Lista', cancelled: 'Anulada' }
const ITEM_STYLE = {
  new: '',
  in_progress: 'bg-sky-900/60',
  ready: 'bg-emerald-900/60 text-emerald-200',
  delivered: 'opacity-50',
  cancelled: 'bg-red-900/50 text-red-200 line-through',
}

function channelLabel(sale) {
  if (sale.channel === 'pedidosya') return 'PedidosYa'
  if (sale.sale_type === 'salon') return sale.salon ?? 'Salón'
  return 'Mostrador'
}

// Un botón, o un bloque sin acción cuando la tarjeta es de solo mirar.
function Tap({ readOnly, onClick, disabled, className, children }) {
  if (readOnly) return <div className={className}>{children}</div>
  return <button type="button" disabled={disabled} onClick={onClick} className={className}>{children}</button>
}

// Tarjeta de una comanda. Tocar el encabezado avanza toda la comanda; tocar un ítem avanza solo ese ítem.
// Si la comanda tiene un aviso (anulación o nota nueva), cualquier toque solo lo da por visto.
// Con `readOnly` (modo "solo mirar") se ve igual pero no tiene acciones.
export default function TicketCard({ ticket, seconds, station, onTicket, onItem, busy, readOnly = false }) {
  const tone = ticket.status === 'cancelled' ? 'late' : ticketTone(seconds, station)
  const alert = ticket.alert
  const sale = ticket.sale
  const headerAction = alert ? 'Tocá para dar por visto' : ticket.status === 'new' ? 'Tocá arriba para empezar' : 'Tocá arriba cuando esté lista'

  return (
    <article className={`flex w-full flex-col overflow-hidden rounded-2xl bg-neutral-800 ring-2 ${alert ? 'ring-4 ring-red-500' : STATUS_RING[ticket.status] ?? 'ring-neutral-500'}`}>
      <Tap readOnly={readOnly} disabled={busy} onClick={() => onTicket(ticket)}
        className={`flex min-h-[88px] flex-col gap-1 px-4 py-3 text-left ${TONE_BAR[tone]} disabled:opacity-70`}>
        <span className="flex w-full items-baseline justify-between gap-3">
          <span className="text-3xl font-bold leading-none">{sale.place}</span>
          <span className="text-3xl font-bold tabular-nums leading-none">{formatElapsed(seconds)}</span>
        </span>
        <span className="flex w-full flex-wrap items-center justify-between gap-x-3 text-base">
          <span>{channelLabel(sale)}{sale.waiter ? ` · ${sale.waiter}` : ''}{ticket.batch ? ` · Tanda ${ticket.batch}` : ''}</span>
          <span className="font-semibold uppercase">{STATUS_LABEL[ticket.status]}</span>
        </span>
        {ticket.is_practice && <span className="w-fit rounded bg-black/40 px-2 text-sm font-bold">PRÁCTICA</span>}
        {ticket.other_sales?.length > 0 && (
          <span className="text-sm">También en: {ticket.other_sales.map((s) => s.place).join(', ')}</span>
        )}
      </Tap>
      {alert && (
        <p className="bg-red-600 px-4 py-2 text-lg font-bold uppercase text-white">
          {alert === 'void' ? (ticket.status === 'cancelled' ? 'Comanda anulada' : 'Hay ítems anulados') : 'Nota nueva'}
        </p>
      )}
      <ul className="flex flex-1 flex-col divide-y divide-neutral-700">
        {ticket.items.map((item) => (
          <li key={item.id}>
            <Tap readOnly={readOnly} disabled={busy || ['cancelled', 'delivered'].includes(item.state)}
              onClick={() => (alert ? onTicket(ticket) : onItem(item))}
              className={`flex min-h-[64px] w-full flex-col px-4 py-3 text-left text-neutral-100 ${ITEM_STYLE[item.state] ?? ''}`}>
              <span className="text-2xl font-semibold leading-tight">
                <span className="mr-2 tabular-nums">{item.quantity}×</span>{item.text}
                {item.state === 'ready' && <span className="ml-2 text-base font-normal">✓ lista</span>}
                {item.state === 'in_progress' && <span className="ml-2 text-base font-normal text-sky-300">en preparación</span>}
              </span>
              {item.modifiers.length > 0 && <span className="text-lg text-neutral-300">{item.modifiers.join(' · ')}</span>}
              {item.note && (
                <span className={`mt-1 w-fit rounded px-2 text-lg font-semibold ${alert === 'note' ? 'bg-amber-400 text-black' : 'bg-amber-200 text-black'}`}>
                  {item.note}
                </span>
              )}
              {item.state === 'cancelled' && item.cancel_reason && (
                <span className="text-base no-underline">ANULADO · {item.cancel_reason}</span>
              )}
            </Tap>
          </li>
        ))}
      </ul>
      {!readOnly && !alert && ticket.status !== 'cancelled' && (
        <p className="px-4 py-2 text-center text-sm text-neutral-400">{headerAction}</p>
      )}
    </article>
  )
}
