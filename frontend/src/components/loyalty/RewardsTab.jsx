import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import loyaltyService from '../../services/loyaltyService'
import { ErrorText, button, input, loyaltyKeys, useLoyaltyMutation } from './shared'
import { categoriesOf, rewardSummary, toggleId } from './rewardItems'

const EMPTY = { name: '', cost: '', variant_ids: [], category_ids: [] }

const normalize = (text) => (text ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

// Qué entrega el premio: categorías enteras (incluye lo que se agregue después) y/o productos sueltos.
function RewardItemsPicker({ variants, value, onChange }) {
  const [q, setQ] = useState('')
  const categories = useMemo(() => categoriesOf(variants), [variants])
  const covered = (v) => value.category_ids.includes(v.category_id)
  const term = normalize(q.trim())
  const visible = term
    ? variants.filter((v) => normalize(`${v.product_name} ${v.variant_name} ${v.category_name}`).includes(term))
    : variants
  const chosen = variants.filter((v) => value.variant_ids.includes(v.id))

  return (
    <div className="w-full space-y-3">
      <div>
        <p className="text-sm font-medium text-gray-700">Categorías enteras</p>
        <div className="mt-1 flex flex-wrap gap-2">
          {categories.map((c) => (
            <label key={c.id} className="inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-sm">
              <input type="checkbox" checked={value.category_ids.includes(c.id)}
                onChange={() => onChange({ ...value, category_ids: toggleId(value.category_ids, c.id) })} />
              {c.name}
            </label>
          ))}
        </div>
      </div>
      <div>
        <p className="text-sm font-medium text-gray-700">Productos sueltos</p>
        {chosen.length > 0 && (
          <div className="mt-1 flex flex-wrap gap-2">
            {chosen.map((v) => (
              <button key={v.id} type="button" className="rounded-full bg-gray-100 px-3 py-1 text-sm hover:bg-gray-200"
                onClick={() => onChange({ ...value, variant_ids: toggleId(value.variant_ids, v.id) })}
                aria-label={`Sacar ${v.product_name} ${v.variant_name}`}>
                {v.product_name} · {v.variant_name} ✕
              </button>
            ))}
          </div>
        )}
        <input className={`${input} mt-2 w-full`} placeholder="Buscar producto…" value={q} onChange={(e) => setQ(e.target.value)} />
        <ul className="mt-1 max-h-56 overflow-y-auto rounded-lg border">
          {visible.map((v) => (
            <li key={v.id} className="border-t first:border-t-0">
              <label className={`flex items-center gap-2 px-3 py-1.5 text-sm ${covered(v) ? 'text-gray-400' : ''}`}>
                <input type="checkbox" disabled={covered(v)} checked={covered(v) || value.variant_ids.includes(v.id)}
                  onChange={() => onChange({ ...value, variant_ids: toggleId(value.variant_ids, v.id) })} />
                <span>{v.product_name} · {v.variant_name}</span>
                <span className="ml-auto text-xs text-gray-400">{covered(v) ? 'por categoría' : v.category_name}</span>
              </label>
            </li>
          ))}
          {visible.length === 0 && <li className="px-3 py-2 text-sm text-gray-500">No hay productos con ese nombre.</li>}
        </ul>
      </div>
    </div>
  )
}

function EditItems({ reward, variants, onDone }) {
  const [value, setValue] = useState({ variant_ids: reward.variant_ids, category_ids: reward.category_ids })
  const save = useLoyaltyMutation(() => loyaltyService.updateReward(reward.id, value))
  return (
    <div className="space-y-2 rounded-lg bg-gray-50 p-3">
      <RewardItemsPicker variants={variants} value={value} onChange={setValue} />
      <div className="flex gap-2">
        <button type="button" className={button(true)} disabled={save.isPending}
          onClick={() => save.mutate(undefined, { onSuccess: onDone })}>Guardar</button>
        <button type="button" className={button()} onClick={onDone}>Cancelar</button>
      </div>
      <ErrorText>{save.errorText}</ErrorText>
    </div>
  )
}

export default function RewardsTab() {
  const { data: rewards = [] } = useQuery({ queryKey: loyaltyKeys.rewards, queryFn: loyaltyService.listRewards })
  const { data: variants = [] } = useQuery({ queryKey: loyaltyKeys.variants(''), queryFn: () => loyaltyService.listVariants('') })
  const [form, setForm] = useState(EMPTY)
  const [editing, setEditing] = useState(null)
  const create = useLoyaltyMutation(() => loyaltyService.createReward({ ...form, cost: Number(form.cost) }))
  const update = useLoyaltyMutation(({ id, body }) => loyaltyService.updateReward(id, body))

  return (
    <div className="space-y-4">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-gray-500"><th className="py-1">Premio</th><th>Entrega cualquiera de</th><th>Costo</th><th>Activo</th><th /></tr></thead>
        <tbody>
          {rewards.map((r) => (
            <RewardRow key={r.id} reward={r} variants={variants} update={update}
              editing={editing === r.id} onEdit={() => setEditing(editing === r.id ? null : r.id)}
              onDone={() => setEditing(null)} />
          ))}
        </tbody>
      </table>
      <ErrorText>{update.errorText}</ErrorText>
      <form className="space-y-3 rounded-lg border p-3"
        onSubmit={(e) => { e.preventDefault(); create.mutate(undefined, { onSuccess: () => setForm(EMPTY) }) }}>
        <p className="font-medium">Nuevo premio</p>
        <div className="flex flex-wrap gap-2">
          <input className={input} placeholder="Nombre (ej.: Café gratis)" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <input className={`${input} w-28`} type="number" min="1" placeholder="Cafecitos" value={form.cost} onChange={(e) => setForm({ ...form, cost: e.target.value })} />
        </div>
        <RewardItemsPicker variants={variants} value={form} onChange={(items) => setForm({ ...form, ...items })} />
        <button type="submit" className={button(true)} disabled={create.isPending}>Agregar premio</button>
        <ErrorText>{create.errorText}</ErrorText>
      </form>
    </div>
  )
}

function RewardRow({ reward: r, variants, update, editing, onEdit, onDone }) {
  return (
    <>
      <tr className="border-t align-top">
        <td className="py-1 pr-2">
          <input key={r.name} className={`${input} w-full font-medium`} defaultValue={r.name} aria-label={`Nombre de ${r.name}`}
            onBlur={(e) => {
              const name = e.target.value.trim()
              if (!name) { e.target.value = r.name; return }
              if (name !== r.name) update.mutate({ id: r.id, body: { name } })
            }} />
        </td>
        <td className="py-2 pr-2">{rewardSummary(r)}</td>
        <td className="whitespace-nowrap py-1">
          <input className={`${input} w-24`} type="number" min="1" defaultValue={r.cost}
            onBlur={(e) => { const cost = Number(e.target.value); if (cost !== r.cost) update.mutate({ id: r.id, body: { cost } }) }} />
          {' '}☕
        </td>
        <td className="py-2">
          <input type="checkbox" checked={r.is_active} aria-label={`Activo ${r.name}`}
            onChange={(e) => update.mutate({ id: r.id, body: { is_active: e.target.checked } })} />
        </td>
        <td className="py-1 text-right">
          <button type="button" className={button()} onClick={onEdit}>{editing ? 'Cerrar' : 'Productos'}</button>
        </td>
      </tr>
      {editing && (
        <tr><td colSpan={5} className="pb-3"><EditItems reward={r} variants={variants} onDone={onDone} /></td></tr>
      )}
    </>
  )
}
