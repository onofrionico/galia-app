import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { posLoyaltyApi } from '../api/posApi'
import { useCatalog } from '../hooks/usePosQueries'
import { useSaleMutation } from '../hooks/useSaleMutation'
import Chip from '../ui/Chip'
import Modal from '../ui/Modal'
import { btn } from '../ui/buttons'
import { groupHint, selectionError, toggleOption } from '../utils/modifiers'
import { missingFor, optionLabel, rewardOptions } from './loyaltyFormat'

const SEARCH_FROM = 8

// Canje de premios: lo hace solo la caja. Un premio puede entregar varios productos: se elige cuál,
// después los agregados, y entra a la venta en $0 (los recargos se regalan).
export default function RedeemModal({ sale, onClose }) {
  const balance = sale.customer?.balance ?? 0
  const { data: rewards = [] } = useQuery({
    queryKey: ['pos', 'loyalty', 'rewards'], queryFn: posLoyaltyApi.getRewards, staleTime: 60_000,
  })
  const { data: catalog } = useCatalog()
  const { run, busy } = useSaleMutation()
  const [reward, setReward] = useState(null)
  const [option, setOption] = useState(null)
  const [selected, setSelected] = useState([])
  const [q, setQ] = useState('')

  const options = reward ? rewardOptions(catalog?.products, reward.variant_ids) : []
  const groups = option?.product.modifier_groups ?? []
  const error = option ? selectionError(groups, selected) : null

  const redeem = async (chosenReward, chosenOption, optionIds) => {
    const done = await run(sale.id, () => posLoyaltyApi.addRedemption(
      sale.id, chosenReward.id, chosenOption.variant.id, optionIds))
    if (done) onClose()
  }
  const pickOption = (chosenReward, chosenOption) => {
    if (chosenOption.product.modifier_groups.length > 0) {
      setOption(chosenOption)
      setSelected([])
    } else {
      redeem(chosenReward, chosenOption, [])
    }
  }
  const start = (chosen) => {
    const available = rewardOptions(catalog?.products, chosen.variant_ids)
    if (available.length === 1 && available[0].product.modifier_groups.length === 0) {
      redeem(chosen, available[0], [])
      return
    }
    setReward(chosen)
    setQ('')
    if (available.length === 1) pickOption(chosen, available[0])
  }
  const back = () => {
    if (option && options.length > 1) setOption(null)
    else { setOption(null); setReward(null) }
  }

  const term = q.trim().toLowerCase()
  const visible = term ? options.filter((o) => optionLabel(o).toLowerCase().includes(term)) : options
  const step = !reward ? 'rewards' : option ? 'modifiers' : 'products'

  return (
    <Modal title={`Canjear · ${sale.customer?.full_name ?? ''} · ${balance} ☕`} onClose={onClose}>
      {step === 'rewards' && (
        <ul className="divide-y">
          {rewards.map((r) => {
            const missing = missingFor(balance, r.cost)
            const closed = r.available_now === false
            return (
              <li key={r.id} className="flex items-center justify-between gap-3 py-3">
                <span className={missing || closed ? 'text-gray-400' : ''}>
                  <span className="block font-medium">{r.name}</span>
                  <span className="text-sm">{r.cost} ☕{missing ? ` · faltan ${missing}` : ''}</span>
                  {r.schedule && <span className="block text-xs">{closed ? 'Solo ' : ''}{r.schedule}</span>}
                </span>
                <button type="button" className={btn('primary')}
                  disabled={busy || closed || missing > 0 || rewardOptions(catalog?.products, r.variant_ids).length === 0}
                  onClick={() => start(r)}>Canjear</button>
              </li>
            )
          })}
          {rewards.length === 0 && <li className="py-3 text-sm text-gray-500">No hay premios activos.</li>}
        </ul>
      )}
      {step === 'products' && (
        <div className="space-y-3">
          <p className="font-medium">{reward.name} · {reward.cost} ☕ <span className="text-sm text-gray-500">¿Qué se lleva?</span></p>
          {options.length >= SEARCH_FROM && (
            <input className="min-h-[44px] w-full rounded-lg border border-gray-300 px-3" placeholder="Buscar…"
              value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
          )}
          <div className="grid max-h-[50vh] grid-cols-2 gap-2 overflow-y-auto">
            {visible.map((o) => (
              <button key={o.variant.id} type="button" className={btn('secondary')} disabled={busy}
                onClick={() => pickOption(reward, o)}>{optionLabel(o)}</button>
            ))}
          </div>
          {visible.length === 0 && <p className="text-sm text-gray-500">No hay productos con ese nombre.</p>}
          <button type="button" className={btn('secondary')} onClick={back}>Volver</button>
        </div>
      )}
      {step === 'modifiers' && (
        <div className="space-y-4">
          <p className="font-medium">{reward.name}: {optionLabel(option)} · {reward.cost} ☕ <span className="text-sm text-gray-500">(los agregados van sin cargo)</span></p>
          {groups.map((group) => (
            <fieldset key={group.id}>
              <legend className="text-sm font-medium text-gray-700">
                {group.name} <span className="font-normal text-gray-500">({groupHint(group)})</span>
              </legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {group.options.map((o) => (
                  <Chip key={o.id} active={selected.includes(o.id)}
                    onClick={() => setSelected((current) => toggleOption(group, current, o.id))}>
                    {o.name}
                  </Chip>
                ))}
              </div>
            </fieldset>
          ))}
          {error && <p className="text-sm text-amber-700">{error}</p>}
          <div className="flex justify-between gap-2">
            <button type="button" className={btn('secondary')} onClick={back}>Volver</button>
            <button type="button" className={btn('primary')} disabled={busy || Boolean(error)}
              onClick={() => redeem(reward, option, selected)}>Confirmar canje</button>
          </div>
        </div>
      )}
    </Modal>
  )
}
