import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { posConfigApi } from '../api/posApi'
import { posKeys } from '../hooks/keys'
import { usePosPermissions } from '../hooks/usePosPermissions'
import CenteredMessage from '../ui/CenteredMessage'
import FloorEditor from './FloorEditor'
import SalonList from './SalonList'

export default function PosConfigPage() {
  const { data: salons = [], isLoading } = useQuery({ queryKey: posKeys.salons, queryFn: posConfigApi.listSalons })
  const [salonId, setSalonId] = useState(null)
  const { fudoMap } = usePosPermissions()
  const current = salons.find((s) => s.id === salonId) ?? salons[0] ?? null

  return (
    <div className="flex h-full">
      <SalonList salons={salons} selectedId={current?.id ?? null} onSelect={setSalonId} />
      <div className="min-w-0 flex-1 overflow-auto p-4">
        {fudoMap && <Link to="/pos/config/fudo" className="mb-3 inline-block text-sm text-galia-plum underline">Medios de pago de Fudo</Link>}
        {isLoading && <CenteredMessage>Cargando…</CenteredMessage>}
        {!isLoading && !current && <CenteredMessage>Creá un salón para empezar.</CenteredMessage>}
        {current && <FloorEditor key={current.id} salon={current} />}
      </div>
    </div>
  )
}
