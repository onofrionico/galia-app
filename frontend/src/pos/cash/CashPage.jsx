import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { posCashApi } from '../api/posApi'
import { posKeys } from '../hooks/keys'
import { useCashSession, useMainRegister } from '../hooks/useCash'
import CenteredMessage from '../ui/CenteredMessage'
import { btn } from '../ui/buttons'
import { argentinaDate, dateTimeLabel, openedBeforeToday } from '../utils/cashMath'
import { formatMoney } from '../utils/money'
import { timeLabel } from '../utils/time'
import BackdatedTag from './BackdatedTag'
import CashSummaryCards from './CashSummaryCards'
import CloseSessionModal, { CloseSummaryModal } from './CloseSessionModal'
import FudoSalesBlock from './FudoSalesBlock'
import MovementList from './MovementList'
import MovementModal from './MovementModal'
import OpenSessionModal from './OpenSessionModal'

function LastClosed({ registerId }) {
  const params = { register_id: registerId, page: 1 }
  const { data } = useQuery({ queryKey: posKeys.cashSessions(params), queryFn: () => posCashApi.listSessions(params) })
  const last = data?.sessions?.find((s) => s.status === 'closed')
  if (!last) return null
  return (
    <p className="text-sm text-gray-600">
      Último cierre: {timeLabel(last.closed_at)} por {last.closed_by?.name} · cobrado {formatMoney(last.collected_net)}
      {last.cash_difference ? ` · diferencia en efectivo ${formatMoney(last.cash_difference)}` : ''}
    </p>
  )
}

function FudoRefresh({ session }) {
  const queryClient = useQueryClient()
  const [state, setState] = useState({ busy: false, warning: null })
  const refresh = async () => {
    setState({ busy: true, warning: null })
    let warning = null
    try {
      const result = await posCashApi.fudoSync(session.id)
      if (!result.ok) warning = result.error
    } catch {
      warning = 'No se pudieron traer las ventas de Fudo'
    }
    await queryClient.invalidateQueries({ queryKey: posKeys.cashSession(session.id) })
    setState({ busy: false, warning })
  }
  const action = (
    <button type="button" className={btn('secondary', 'px-2 py-1 text-xs')} disabled={state.busy} onClick={refresh}>
      {state.busy ? 'Trayendo…' : 'Actualizar Fudo'}
    </button>
  )
  return <FudoSalesBlock summary={session.summary} action={action} warning={state.warning} />
}

export default function CashPage() {
  const { register, openSessionId, isLoading, isError } = useMainRegister()
  const { data: session, isError: sessionError, isFetching: sessionFetching } = useCashSession(openSessionId)
  const [modal, setModal] = useState(null)
  const [closedResult, setClosedResult] = useState(null)
  const close = () => setModal(null)
  // El resultado del cierre vive acá: al cerrar, la caja deja de estar abierta y este componente cambia de rama.
  const closeSummary = closedResult && <CloseSummaryModal result={closedResult} onClose={() => setClosedResult(null)} />

  if (isLoading) return <CenteredMessage>Cargando caja…</CenteredMessage>
  if (isError) return <CenteredMessage>No se pudo cargar la caja.</CenteredMessage>
  if (!register) return <CenteredMessage>No hay ninguna caja configurada.</CenteredMessage>

  if (!openSessionId) {
    return (
      <div className="mx-auto max-w-xl space-y-4 p-6 text-center">
        <h2 className="text-2xl font-semibold text-galia-plum">{register.name} cerrada</h2>
        <button type="button" className={btn('primary', 'text-lg')} onClick={() => setModal('open')}>Abrir caja</button>
        <LastClosed registerId={register.id} />
        {modal === 'open' && <OpenSessionModal register={register} onClose={close} />}
        {closeSummary}
      </div>
    )
  }
  if (!session && sessionError) return <CenteredMessage>No se pudo cargar la caja.</CenteredMessage>
  if (!session) return <CenteredMessage>Cargando caja…</CenteredMessage>

  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-galia-plum">{session.register.name}</h2>
          <p className="text-sm text-gray-600">
            Abierta {openedBeforeToday(session, argentinaDate(new Date().toISOString()))
              ? `el ${dateTimeLabel(session.opened_at)}` : timeLabel(session.opened_at)} por {session.opened_by?.name} · fondo {formatMoney(session.opening_float)}
            {session.backdated && <BackdatedTag />}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={btn('secondary')} onClick={() => setModal('expense')}>Gasto</button>
          <button type="button" className={btn('secondary')} onClick={() => setModal('withdrawal')}>Retiro</button>
          <button type="button" className={btn('secondary')} onClick={() => setModal('deposit')}>Ingreso</button>
          <button type="button" className={btn('primary')} onClick={() => setModal('close')}>Cerrar caja</button>
        </div>
      </header>
      <CashSummaryCards summary={session.summary} />
      <FudoRefresh session={session} />
      <h3 className="font-semibold">Movimientos</h3>
      <MovementList session={session} />
      {['expense', 'withdrawal', 'deposit'].includes(modal) && <MovementModal session={session} kind={modal} onClose={close} />}
      {modal === 'close' && (
        <CloseSessionModal session={session} refreshing={sessionFetching} onClose={close}
          onClosed={(result) => { setClosedResult(result); setModal(null) }} />
      )}
      {closeSummary}
    </div>
  )
}
