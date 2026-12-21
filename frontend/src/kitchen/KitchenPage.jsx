import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { useWakeLock } from '@/camarero/hooks/useWakeLock'
import { errorMessage } from '@/pos/utils/errors'
import { kitchenApi, kitchenKeys } from './kitchenApi'
import {
  allDay, clockOffset, countByStatus, elapsedSeconds, formatElapsed, isWatchOnly, newTicketIds, readStation,
  splitBoard, writeStation,
} from './kitchen'
import { beep, enableSound } from './sound'
import TicketCard from './TicketCard'

const POLL_MS = 3000
const UNDO_MS = 10_000
const CHANGE_STATION_HOLD_MS = 3000

function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs)
    return () => clearInterval(id)
  }, [intervalMs])
  return now
}

// Cada estación tiene dos botones: entrar para usarla o "Solo mirar" (ver las comandas sin marcar nada).
function StationPicker({ onPick }) {
  const { data: stations, isLoading, error } = useQuery({ queryKey: kitchenKeys.stations, queryFn: kitchenApi.stations })
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-6 bg-neutral-900 p-6 text-neutral-100">
      <h1 className="text-3xl font-semibold">¿Qué estación es esta pantalla?</h1>
      {isLoading && <p className="text-xl text-neutral-400">Cargando…</p>}
      {error && <p className="text-xl text-red-400">{errorMessage(error)}</p>}
      {stations?.length === 0 && (
        <p className="max-w-lg text-center text-xl text-neutral-400">
          No hay estaciones con pantalla. Activala en Ajustes del POS → Estaciones de preparación.
        </p>
      )}
      <div className="flex flex-wrap justify-center gap-4">
        {stations?.map((s) => (
          <div key={s.id} className="flex flex-col gap-2">
            <button type="button" onClick={() => onPick(s.id)}
              className="min-h-[120px] min-w-[240px] rounded-2xl bg-neutral-700 px-8 text-3xl font-semibold active:bg-neutral-600">
              {s.name}
            </button>
            <button type="button" onClick={() => onPick(s.id, { watchOnly: true })}
              className="min-h-[56px] rounded-xl border border-amber-400 px-6 text-xl font-semibold text-amber-300 active:bg-neutral-800">
              Solo mirar
            </button>
          </div>
        ))}
      </div>
      {stations?.length > 0 && (
        <p className="max-w-lg text-center text-lg text-neutral-400">
          Solo mirar muestra las comandas sin marcar nada: no cambia la operación.
        </p>
      )}
    </div>
  )
}

function StartOverlay({ onStart }) {
  return (
    <button type="button" onClick={onStart}
      className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-3 bg-neutral-950/95 text-neutral-100">
      <span className="text-4xl font-semibold">Tocá para empezar</span>
      <span className="text-xl text-neutral-400">Así la pantalla puede sonar cuando entra una comanda.</span>
    </button>
  )
}

// Nombre de la estación: mantenerlo apretado 3 s permite cambiarla (para que no se cambie sin querer).
function StationName({ name, onChange }) {
  const timer = useRef(null)
  const start = () => { timer.current = setTimeout(onChange, CHANGE_STATION_HOLD_MS) }
  const cancel = () => clearTimeout(timer.current)
  return (
    <button type="button" onPointerDown={start} onPointerUp={cancel} onPointerLeave={cancel} onContextMenu={(e) => e.preventDefault()}
      className="select-none text-3xl font-bold" title="Mantené apretado para cambiar de estación">
      {name}
    </button>
  )
}

function AllDay({ tickets, onClose }) {
  const rows = allDay(tickets)
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/60" onClick={onClose} role="presentation">
      <aside className="h-full w-full max-w-md overflow-y-auto bg-neutral-800 p-6" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-3xl font-semibold">Todo el día</h2>
          <button type="button" onClick={onClose} className="min-h-[64px] rounded-xl bg-neutral-700 px-6 text-xl">Cerrar</button>
        </div>
        <p className="mb-4 text-lg text-neutral-400">Lo que falta hacer, sumado entre todas las comandas.</p>
        <ul className="divide-y divide-neutral-700">
          {rows.map((row) => (
            <li key={row.text} className="flex items-baseline gap-4 py-3 text-2xl">
              <span className="w-16 text-right font-bold tabular-nums">{row.quantity}</span>
              <span>{row.text}</span>
            </li>
          ))}
          {rows.length === 0 && <li className="py-3 text-xl text-neutral-400">No hay nada pendiente.</li>}
        </ul>
      </aside>
    </div>
  )
}

// Modo "solo mirar" (/cocina?solo_mirar=1): muestra las comandas y "Todo el día" igual que la pantalla de la
// estación, pero sin acciones. No cambia el estado de ninguna comanda ni cuenta como la pantalla conectada.
function WatchOnlyBar({ onExit }) {
  return (
    <div className="flex items-center gap-4 bg-amber-400 px-5 py-2 text-xl font-semibold text-black">
      <p>Solo mirar: esta pantalla no marca nada. Las comandas siguen como siempre.</p>
      <button type="button" onClick={onExit} className="ml-auto rounded-lg bg-black/10 px-4 py-1 active:bg-black/20">
        Salir
      </button>
    </div>
  )
}

export default function KitchenPage() {
  useWakeLock()
  const [searchParams, setSearchParams] = useSearchParams()
  const watchOnly = isWatchOnly(searchParams)
  const queryClient = useQueryClient()
  const [stationId, setStationId] = useState(readStation)
  const [started, setStarted] = useState(false)
  const [showAllDay, setShowAllDay] = useState(false)
  const [undo, setUndo] = useState(null)
  const [error, setError] = useState(null)
  const seenIds = useRef(null)
  const now = useNow()

  const board = useQuery({
    queryKey: kitchenKeys.board(stationId, watchOnly),
    queryFn: () => kitchenApi.board(stationId, { watchOnly }),
    enabled: Boolean(stationId),
    refetchInterval: POLL_MS,
    refetchIntervalInBackground: true,
    retry: false,
  })

  // Si la estación dejó de tener pantalla (o no existe), vuelve a pedir que se elija.
  useEffect(() => {
    if (board.error?.response?.status === 404) {
      writeStation(null)
      setStationId(null)
    }
  }, [board.error])

  const tickets = board.data?.tickets ?? []
  const station = board.data?.station
  const offset = clockOffset(board.data?.server_time, board.dataUpdatedAt || Date.now())

  useEffect(() => {
    if (!board.data) return
    const fresh = newTicketIds(seenIds.current, tickets)
    seenIds.current = new Set(tickets.map((t) => t.id))
    if (fresh.length && started) beep()
  }, [board.data])

  useEffect(() => {
    if (!undo) return undefined
    const id = setTimeout(() => setUndo(null), Math.max(0, undo.until - Date.now()))
    return () => clearTimeout(id)
  }, [undo])

  const refresh = () => queryClient.invalidateQueries({ queryKey: kitchenKeys.board(stationId, watchOnly) })
  const action = useMutation({
    mutationFn: ({ fn, id }) => fn(id),
    onSuccess: (_data, variables) => {
      setError(null)
      if (variables.undo) setUndo({ ...variables.undo, until: Date.now() + UNDO_MS })
      else setUndo(null)
      refresh()
    },
    onError: (err) => { setError(errorMessage(err)); refresh() },
  })

  // "Solo mirar" no recuerda la estación: así, al volver a entrar por el menú, se elige de nuevo y no se termina
  // marcando comandas sin querer desde el mismo dispositivo.
  const pickStation = (id, { watchOnly: watch = false } = {}) => {
    if (!watch) writeStation(id)
    setStationId(id)
    seenIds.current = null
    if (id != null) setSearchParams(watch ? { solo_mirar: '1' } : {}, { replace: true })
  }
  // Salir de "Solo mirar" vuelve a la lista de estaciones, sin el modo.
  const exitWatchOnly = () => {
    setStationId(null)
    seenIds.current = null
    setSearchParams({}, { replace: true })
  }
  const start = () => {
    enableSound()
    setStarted(true)
    document.documentElement.requestFullscreen?.().catch(() => {})
  }

  if (!stationId) return <StationPicker onPick={pickStation} />

  const onTicket = (ticket) => {
    if (watchOnly) return undefined
    if (ticket.alert) return action.mutate({ fn: kitchenApi.ack, id: ticket.id })
    if (ticket.status === 'ready') return action.mutate({ fn: kitchenApi.backTicket, id: ticket.id })
    return action.mutate({ fn: kitchenApi.advanceTicket, id: ticket.id, undo: { fn: kitchenApi.backTicket, id: ticket.id } })
  }
  const onItem = (item) => {
    if (watchOnly) return undefined
    if (item.state === 'ready') return action.mutate({ fn: kitchenApi.backItem, id: item.id })
    return action.mutate({ fn: kitchenApi.advanceItem, id: item.id, undo: { fn: kitchenApi.backItem, id: item.id } })
  }

  const { active, ready } = splitBoard(tickets)
  const counts = countByStatus(tickets)
  const seconds = (ticket) => elapsedSeconds(ticket.created_at, now, offset)
  const offline = Boolean(board.error) && board.error?.response?.status !== 404

  return (
    <div className="flex h-dvh flex-col bg-neutral-900 text-neutral-100">
      {!started && <StartOverlay onStart={start} />}
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-neutral-700 px-5 py-3">
        <StationName name={station?.name ?? '…'} onChange={() => pickStation(null)} />
        <span className="text-2xl tabular-nums text-neutral-300">
          {new Date(now).toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', hour12: false })}
        </span>
        <span className="flex gap-4 text-xl">
          <span>Nuevas <b className="tabular-nums">{counts.new}</b></span>
          <span className="text-sky-300">En preparación <b className="tabular-nums">{counts.inProgress}</b></span>
          <span className="text-emerald-300">Listas <b className="tabular-nums">{counts.ready}</b></span>
        </span>
        <button type="button" onClick={() => setShowAllDay(true)}
          className="ml-auto min-h-[64px] rounded-xl bg-neutral-700 px-6 text-xl font-semibold active:bg-neutral-600">
          Todo el día
        </button>
      </header>
      {watchOnly && <WatchOnlyBar onExit={exitWatchOnly} />}
      {offline && (
        <p className="bg-red-700 px-5 py-2 text-xl font-semibold">Sin conexión con Galia. Se muestra lo último que llegó.</p>
      )}
      {error && (
        <button type="button" onClick={() => setError(null)} className="bg-amber-500 px-5 py-2 text-left text-xl font-semibold text-black">
          {error}
        </button>
      )}

      <main className="min-h-0 flex-1 overflow-y-auto p-4">
        {active.length === 0 && !board.isLoading && (
          <p className="mt-20 text-center text-3xl text-neutral-500">No hay comandas pendientes.</p>
        )}
        <div className="grid grid-cols-[repeat(auto-fill,minmax(300px,1fr))] items-start gap-4">
          {active.map((ticket) => (
            <TicketCard key={ticket.id} ticket={ticket} seconds={seconds(ticket)} station={station}
              onTicket={onTicket} onItem={onItem} busy={action.isPending} readOnly={watchOnly} />
          ))}
        </div>
      </main>

      {ready.length > 0 && (
        <section className="border-t border-neutral-700 bg-neutral-950 px-4 py-3">
          <h2 className="mb-2 text-xl font-semibold text-emerald-300">
            Listas para retirar{watchOnly ? '' : ' · tocá una para volverla a preparación'}
          </h2>
          <div className="flex gap-3 overflow-x-auto pb-1">
            {ready.map((ticket) => {
              const body = (
                <>
                  <span className="block text-2xl font-bold">{ticket.sale.place}</span>
                  <span className="block text-base">
                    Lista hace {formatElapsed(elapsedSeconds(ticket.ready_at, now, offset))}
                    {ticket.sale.waiter ? ` · ${ticket.sale.waiter}` : ''}
                  </span>
                </>
              )
              const className = 'min-h-[72px] min-w-[200px] shrink-0 rounded-xl bg-emerald-800 px-4 py-2 text-left'
              if (watchOnly) return <div key={ticket.id} className={className}>{body}</div>
              return (
                <button key={ticket.id} type="button" disabled={action.isPending} onClick={() => onTicket(ticket)}
                  className={`${className} active:bg-emerald-700`}>
                  {body}
                </button>
              )
            })}
          </div>
        </section>
      )}

      {undo && !watchOnly && (
        <button type="button" disabled={action.isPending} onClick={() => action.mutate({ fn: undo.fn, id: undo.id })}
          className="fixed bottom-6 left-1/2 z-30 min-h-[72px] -translate-x-1/2 rounded-full bg-white px-10 text-2xl font-bold text-black shadow-2xl">
          Deshacer
        </button>
      )}
      {showAllDay && <AllDay tickets={active} onClose={() => setShowAllDay(false)} />}
    </div>
  )
}
