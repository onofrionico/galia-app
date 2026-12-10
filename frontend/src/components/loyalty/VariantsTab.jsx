import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import loyaltyService from '../../services/loyaltyService'
import { ErrorText, input, loyaltyKeys, useLoyaltyMutation } from './shared'

// Cafecitos por variante, agrupados por producto. "Todas" aplica el mismo valor a todas las variantes del producto.
// El filtro de categoría se aplica en el cliente. Las opciones salen del listado sin búsqueda, para que no cambien al tipear.
export default function VariantsTab() {
  const [q, setQ] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const { data: variants = [] } = useQuery({ queryKey: loyaltyKeys.variants(q), queryFn: () => loyaltyService.listVariants(q) })
  const { data: allVariants = [] } = useQuery({ queryKey: loyaltyKeys.variants(''), queryFn: () => loyaltyService.listVariants('') })
  const save = useLoyaltyMutation(({ ids, value }) => loyaltyService.setVariantCafecitos(ids, value))
  const categories = useMemo(() => {
    const map = new Map()
    allVariants.forEach((v) => { if (v.category_id != null) map.set(String(v.category_id), v.category_name) })
    return [...map.entries()].sort((a, b) => a[1].localeCompare(b[1], 'es'))
  }, [allVariants])
  const products = useMemo(() => {
    const map = new Map()
    variants.filter((v) => !categoryId || String(v.category_id) === categoryId).forEach((v) => {
      if (!map.has(v.product_id)) map.set(v.product_id, { id: v.product_id, name: v.product_name, variants: [] })
      map.get(v.product_id).variants.push(v)
    })
    return [...map.values()]
  }, [variants])

  const commit = (ids, raw, current) => {
    const value = Number(raw)
    if (Number.isInteger(value) && value >= 0 && value !== current) save.mutate({ ids, value })
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row">
        <input className={`${input} w-full`} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar producto" />
        <select className={`${input} sm:w-56`} value={categoryId} onChange={(e) => setCategoryId(e.target.value)} aria-label="Filtrar por categoría">
          <option value="">Todas las categorías</option>
          {categories.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </div>
      <ErrorText>{save.errorText}</ErrorText>
      <ul className="divide-y rounded-lg border">
        {products.map((p) => (
          <li key={p.id} className="px-3 py-2">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium">{p.name}</span>
              {p.variants.length > 1 && (
                <span className="flex items-center gap-1 text-sm">
                  Todas:
                  <input className={`${input} w-20`} type="number" min="0" placeholder="—" aria-label={`Cafecitos de todas las variantes de ${p.name}`}
                    onKeyDown={(e) => { if (e.key === 'Enter') commit(p.variants.map((v) => v.id), e.target.value, null) }} />
                  <span className="text-gray-500">(Enter)</span>
                </span>
              )}
            </div>
            <div className="mt-1 flex flex-wrap gap-3">
              {p.variants.map((v) => (
                <label key={`${v.id}-${v.cafecitos}`} className="flex items-center gap-1 text-sm">
                  {v.variant_name}
                  <input className={`${input} w-20`} type="number" min="0" defaultValue={v.cafecitos}
                    onBlur={(e) => commit([v.id], e.target.value, v.cafecitos)} /> ☕
                </label>
              ))}
            </div>
          </li>
        ))}
      </ul>
      {products.length === 0 && <p className="text-sm text-gray-500">No hay productos para ese filtro.</p>}
      {save.isPending && <p className="text-sm text-gray-500">Guardando…</p>}
    </div>
  )
}
