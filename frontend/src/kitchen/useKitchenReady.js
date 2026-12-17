import { useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { kitchenApi, kitchenKeys } from './kitchenApi'
import { newReadyKeys } from './kitchen'

const POLL_MS = 5000

// Lo listo para retirar en todas las estaciones. `onFresh(tickets)` avisa lo que apareció desde la consulta
// anterior (el camarero vibra con eso).
export function useKitchenReady({ enabled = true, onFresh } = {}) {
  const seen = useRef(null)
  const onFreshRef = useRef(onFresh)
  onFreshRef.current = onFresh
  const query = useQuery({
    queryKey: kitchenKeys.ready,
    queryFn: kitchenApi.ready,
    enabled,
    refetchInterval: POLL_MS,
    refetchIntervalInBackground: false,
    retry: false,
  })
  useEffect(() => {
    if (!query.data) return
    const tickets = query.data.tickets ?? []
    const { keys, fresh } = newReadyKeys(seen.current, tickets)
    seen.current = keys
    if (fresh.length) onFreshRef.current?.(tickets.filter((t) => fresh.includes(`${t.id}:${t.sale?.id}`)))
  }, [query.data])
  return query
}
