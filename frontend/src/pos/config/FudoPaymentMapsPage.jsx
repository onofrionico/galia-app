import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { fudoMapsApi } from '../api/posApi'
import { posKeys } from '../hooks/keys'
import CenteredMessage from '../ui/CenteredMessage'
import { parseServerDate } from '../utils/time'

const INFORMATIVE = ''
const REGISTER_EVENT = '__register__'

function History({ events, methods, registers }) {
  const methodName = (id) => (id == null ? 'Solo informativo' : methods.find((m) => m.id === id)?.name ?? `#${id}`)
  const registerName = (id) => (id == null ? '—' : registers.find((r) => r.id === id)?.name ?? `#${id}`)
  if (events.length === 0) return <p className="text-sm text-gray-500">Sin cambios todavía.</p>
  return (
    <ol className="space-y-1 text-sm">
      {events.map((e) => (
        <li key={e.id}>
          {parseServerDate(e.created_at).toLocaleString('es-AR', { dateStyle: 'short', timeStyle: 'short' })} · {e.user} ·{' '}
          {e.fudo_name === REGISTER_EVENT
            ? `Caja que recibe Fudo: ${registerName(e.old_value)} → ${registerName(e.new_value)}`
            : `${e.fudo_name}: ${methodName(e.old_value)} → ${methodName(e.new_value)}`}
        </li>
      ))}
    </ol>
  )
}

export default function FudoPaymentMapsPage() {
  const queryClient = useQueryClient()
  const { data, isLoading, isError } = useQuery({ queryKey: posKeys.fudoMaps, queryFn: fudoMapsApi.list })
  const { data: events = [] } = useQuery({ queryKey: posKeys.fudoMapsHistory, queryFn: fudoMapsApi.history })
  const refresh = (fresh) => {
    queryClient.setQueryData(posKeys.fudoMaps, fresh)
    queryClient.invalidateQueries({ queryKey: posKeys.fudoMapsHistory })
  }
  const setMap = useMutation({ mutationFn: ({ name, id }) => fudoMapsApi.set(name, id), onSuccess: refresh })
  const setRegister = useMutation({ mutationFn: fudoMapsApi.setRegister, onSuccess: refresh })

  if (isLoading) return <CenteredMessage>Cargando…</CenteredMessage>
  if (isError || !data) return <CenteredMessage>No se pudo cargar la configuración.</CenteredMessage>
  const receiving = data.registers.find((r) => r.receives_fudo)?.id ?? data.registers[0]?.id ?? ''
  const error = setMap.error || setRegister.error

  return (
    <div className="mx-auto max-w-3xl space-y-6 overflow-y-auto p-4">
      <Link to="/pos/config" className="text-galia-plum underline">← Configuración</Link>
      <h2 className="text-xl font-semibold text-galia-plum">Medios de pago de Fudo</h2>
      <p className="text-sm text-gray-600">
        Elegí a qué medio de Galia se suma cada medio de Fudo en el arqueo. Lo que va como “Solo informativo” se muestra
        en el turno pero no entra en lo esperado de la caja.
      </p>
      {error && <p className="text-sm text-red-700">{error.response?.data?.error ?? 'No se pudo guardar'}</p>}
      <table className="w-full rounded-xl bg-white text-sm shadow-sm">
        <thead><tr className="border-b text-left text-gray-500"><th className="p-3">Medio en Fudo</th><th>Se suma a</th></tr></thead>
        <tbody>
          {data.maps.map((m) => (
            <tr key={m.fudo_name} className="border-b last:border-0">
              <td className="p-3">
                {m.fudo_name}
                {!m.configured && <span className="ml-2 rounded bg-amber-100 px-1 text-xs text-amber-800">sin configurar</span>}
              </td>
              <td>
                <select value={m.payment_method_id ?? INFORMATIVE} disabled={setMap.isPending}
                  onChange={(e) => setMap.mutate({ name: m.fudo_name, id: e.target.value === INFORMATIVE ? null : Number(e.target.value) })}
                  className="rounded-lg border border-gray-300 px-2 py-1">
                  <option value={INFORMATIVE}>Solo informativo</option>
                  {data.payment_methods.filter((p) => p.is_active || p.id === m.payment_method_id).map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {data.registers.length > 1 && (
        <label className="block text-sm font-medium text-gray-700">Caja de Galia que recibe las ventas de Fudo
          <select value={receiving} disabled={setRegister.isPending}
            onChange={(e) => setRegister.mutate(Number(e.target.value))}
            className="ml-2 rounded-lg border border-gray-300 px-2 py-1">
            {data.registers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </label>
      )}
      <h3 className="font-semibold">Historial de cambios</h3>
      <History events={events} methods={data.payment_methods} registers={data.registers} />
    </div>
  )
}
