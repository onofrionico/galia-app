import { useEffect, useMemo, useRef, useState } from 'react'
import { RefreshCw, X } from 'lucide-react'
import { posApi } from '../api/posApi'
import { useCatalog } from '../hooks/usePosQueries'
import { useSaleMutation } from '../hooks/useSaleMutation'
import Chip from '../ui/Chip'
import Modal from '../ui/Modal'
import { useModalPresentation } from '../ui/ModalPresentation'
import { btn } from '../ui/buttons'
import { filterProducts, needsDetail, priceLabel } from '../utils/catalog'
import { formatQuantity } from '../utils/money'
import ProductDetailStep from './ProductDetailStep'

export const saleTitle = (sale) => (sale.table ? sale.table.label : `Mostrador #${sale.number}`)

export default function AddProductsModal({ sale, onClose }) {
  const { data, isLoading, isError, refetch, isFetching } = useCatalog()
  const [query, setQuery] = useState('')
  const [categoryId, setCategoryId] = useState(null)
  const [detail, setDetail] = useState(null)
  const [added, setAdded] = useState([])
  const { run, busy } = useSaleMutation()
  const inputRef = useRef(null)
  // En el celular no se enfoca el buscador: el teclado taparía la carta.
  const autoFocus = useModalPresentation() !== 'sheet'

  const products = useMemo(
    () => filterProducts(data?.products ?? [], { query, categoryId }),
    [data, query, categoryId],
  )

  useEffect(() => {
    if (!detail && autoFocus) inputRef.current?.focus()
  }, [detail, autoFocus])

  // Un chip por renglón de la venta: si el backend sumó la unidad a un renglón igual, el chip suma también.
  const remember = (item, name, quantity) => setAdded((list) => (
    list.some((e) => e.id === item.id)
      ? list.map((e) => (e.id === item.id ? { ...e, quantity: e.quantity + quantity } : e))
      : [...list, { id: item.id, name, quantity }]
  ))

  const add = async (product, { variantId, quantity = 1, optionIds = [] }) => {
    const before = new Map(sale.items.map((i) => [i.id, Number(i.quantity)]))
    const result = await run(sale.id, () => posApi.addItem(sale.id, {
      product_variant_id: variantId, quantity, modifier_option_ids: optionIds,
    }))
    if (result) {
      const item = result.items.find((i) => !before.has(i.id))
        ?? result.items.find((i) => i.status === 'pending' && Number(i.quantity) > before.get(i.id))
      if (item) remember(item, product.name, Number(quantity))
      setDetail(null)
      // El buscador vuelve a cero para buscar el siguiente producto sin borrar a mano.
      setQuery('')
      if (autoFocus) inputRef.current?.focus()
    }
  }

  // Un toque agrega una unidad a la tanda. Solo se abre el detalle si hay variante o modificadores para elegir.
  // La nota no se pide acá: se agrega después, tocando el ítem en el detalle de la venta.
  const choose = (product) => {
    if (needsDetail(product)) setDetail(product)
    else add(product, { variantId: product.variants[0].id })
  }

  // Quitar una unidad tocada por error antes de confirmar la tanda (la última borra el renglón).
  const undo = async (entry) => {
    const item = sale.items.find((i) => i.id === entry.id)
    if (!item) {
      setAdded((list) => list.filter((e) => e.id !== entry.id))
      return
    }
    const step = Math.min(1, entry.quantity)
    const left = Number(item.quantity) - step
    const result = await run(sale.id, () => (left > 0
      ? posApi.setItemQuantity(sale.id, entry.id, left)
      : posApi.deleteItem(sale.id, entry.id)))
    if (result) {
      setAdded((list) => list
        .map((e) => (e.id === entry.id ? { ...e, quantity: e.quantity - step } : e))
        .filter((e) => e.quantity > 0 && (left > 0 || e.id !== entry.id)))
    }
  }

  // "Listo" solo cierra: la tanda queda pendiente en la venta, para agregar notas y confirmarla desde ahí.

  const onSearchKey = (event) => {
    if (event.key === 'Enter' && products[0] && !busy) {
      event.preventDefault()
      choose(products[0])
    }
  }

  // Al buscar, los resultados van primero: en el celular, con el teclado abierto, las categorías los tapaban.
  const searching = query.trim() !== ''

  const categories = (
    <div className={`${searching ? 'mt-4' : 'mt-3'} flex flex-wrap items-center gap-2`}>
      <Chip active={categoryId === null} onClick={() => setCategoryId(null)}>Todos</Chip>
      {(data?.categories ?? []).map((category) => (
        <Chip key={category.id} active={categoryId === category.id} onClick={() => setCategoryId(category.id)}>
          {category.name}
        </Chip>
      ))}
      <button type="button" onClick={() => refetch()} disabled={isFetching}
        className="ml-auto flex items-center gap-1 text-sm text-gray-600 hover:text-galia-plum">
        <RefreshCw size={14} /> Recargar carta
      </button>
    </div>
  )

  const results = (
    <>
      {isLoading && <p className="mt-6 text-center text-gray-500">Cargando carta…</p>}
      {isError && <p className="mt-6 text-center text-red-700">No se pudo cargar la carta.</p>}

      <div className={`${searching ? 'mt-3' : 'mt-4'} grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4`}>
        {products.map((product) => (
          <button key={product.id} type="button" disabled={busy} onClick={() => choose(product)}
            className="flex h-20 w-full flex-col justify-between rounded-lg border border-gray-300 bg-white p-2 text-left hover:border-galia-plum disabled:opacity-50">
            <span className="line-clamp-2 text-sm font-medium">{product.name}</span>
            <span className="text-xs text-gray-600">{priceLabel(product)}</span>
          </button>
        ))}
      </div>
      {!isLoading && products.length === 0 && <p className="mt-6 text-center text-gray-500">Sin resultados.</p>}
    </>
  )

  const footer = (
    <div className="flex items-center justify-between gap-3">
      <ul className="flex min-w-0 flex-1 flex-wrap gap-1.5" aria-label="Agregados a la tanda">
        {added.map((entry) => (
          <li key={entry.id} className="flex items-center gap-1 rounded-full bg-galia-cream py-0.5 pl-2.5 pr-1 text-sm">
            {formatQuantity(entry.quantity)} {entry.name}
            <button type="button" aria-label={`Quitar una unidad de ${entry.name}`} disabled={busy} onClick={() => undo(entry)}
              className="rounded-full p-0.5 text-gray-600 hover:bg-gray-200 disabled:opacity-40">
              <X size={14} />
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className={btn('primary', 'flex-shrink-0')} onClick={onClose}>Listo</button>
    </div>
  )

  return (
    <Modal title={`Agregar a ${saleTitle(sale)}`} onClose={onClose} size="lg" footer={footer}>
      {detail ? (
        <ProductDetailStep product={detail} busy={busy} onBack={() => setDetail(null)}
          onAdd={(choice) => add(detail, choice)} />
      ) : (
        <>
          <input ref={inputRef} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onSearchKey}
            placeholder="Buscar producto… (Enter agrega el primero)" aria-label="Buscar producto"
            className="w-full rounded-lg border border-gray-300 px-4 py-3 text-lg focus:border-galia-plum focus:outline-none" />
          {searching ? (
            <>
              {results}
              {categories}
            </>
          ) : (
            <>
              {categories}
              {results}
            </>
          )}
        </>
      )}
    </Modal>
  )
}
