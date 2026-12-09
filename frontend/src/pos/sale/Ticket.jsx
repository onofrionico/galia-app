import { useState } from 'react'
import { ChevronDown, ChevronRight, MessageSquare, X } from 'lucide-react'
import { discountLabel, formatMoney, formatQuantity } from '../utils/money'
import { groupTicketItems } from '../utils/saleLayout'
import TicketItem from './TicketItem'

// El mismo producto pedido en varias tandas: un renglón con el total; al tocarlo se abren los ítems de
// cada tanda, que son los que se anulan, se descuentan o llevan nota.
function TicketGroup({ group, row, discountsFor }) {
  const [open, setOpen] = useState(false)
  const [first] = group.items
  const details = [first.variant_name, ...first.modifiers.map((m) => m.option_name)].filter(Boolean).join(' · ')
  const discounts = group.items.flatMap(discountsFor)
  const batches = [...new Set(group.items.map((i) => i.batch))].sort((a, b) => a - b)
  const Chevron = open ? ChevronDown : ChevronRight
  return (
    <li className="py-1.5">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        className="flex w-full items-start justify-between gap-2 rounded px-1 py-1 text-left hover:bg-gray-50">
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1 break-words font-medium">
            <Chevron size={16} className="flex-shrink-0 text-gray-500" />
            {formatQuantity(group.quantity)} × {first.product_name}
          </span>
          {details && <span className="block pl-5 text-xs text-gray-500">{details}</span>}
          {first.note && (
            <span className="flex items-center gap-1 pl-5 text-xs italic text-gray-600">
              <MessageSquare size={12} className="flex-shrink-0" /> “{first.note}”
            </span>
          )}
          <span className="block pl-5 text-xs text-gray-400">Tandas {batches.join(', ')}</span>
        </span>
        <span className="whitespace-nowrap font-medium">{formatMoney(group.lineTotal)}</span>
      </button>
      {!open && discounts.map((discount) => (
        <div key={discount.id} className="flex items-center justify-between pl-6 pr-1 text-xs text-green-700">
          <span>Descuento {discountLabel(discount)}{discount.reason ? ` · ${discount.reason}` : ''}</span>
          <span>−{formatMoney(discount.amount)}</span>
        </div>
      ))}
      {open && <ul className="ml-5 divide-y border-l pl-2">{group.items.map((item) => row(item, true))}</ul>}
    </li>
  )
}

function Totals({ sale, saleDiscounts, activeDiscountCount, canRemove, onRemoveDiscount, busy }) {
  return (
    <dl className="space-y-1 border-t pt-3 text-sm">
      <div className="flex justify-between"><dt>Subtotal</dt><dd>{formatMoney(sale.subtotal)}</dd></div>
      {saleDiscounts.map((discount) => (
        <div key={discount.id} className="flex items-center justify-between text-green-700">
          <dt>Descuento {discountLabel(discount)}{discount.reason ? ` · ${discount.reason}` : ''}</dt>
          <dd className="flex items-center gap-1">
            −{formatMoney(discount.amount)}
            {canRemove && (
              <button type="button" aria-label="Quitar descuento" disabled={busy}
                onClick={() => onRemoveDiscount(discount)} className="rounded p-0.5 hover:bg-green-50">
                <X size={12} />
              </button>
            )}
          </dd>
        </div>
      ))}
      {/* Suma de los descuentos ya listados (por renglón y de la venta): solo si hay más de uno. */}
      {activeDiscountCount > 1 && sale.discount_total > 0 && (
        <div className="flex justify-between text-green-700"><dt>Total descuentos</dt><dd>−{formatMoney(sale.discount_total)}</dd></div>
      )}
      <div className="flex justify-between text-base font-semibold"><dt>Total</dt><dd>{formatMoney(sale.total)}</dd></div>
      {sale.paid_total > 0 && (
        <>
          <div className="flex justify-between"><dt>Pagado</dt><dd>{formatMoney(sale.paid_total)}</dd></div>
          <div className="flex justify-between font-semibold text-galia-plum"><dt>Saldo</dt><dd>{formatMoney(sale.balance)}</dd></div>
        </>
      )}
    </dl>
  )
}

export default function Ticket({ sale, perms, handlers, busy }) {
  const active = sale.discounts.filter((d) => d.is_active)
  const discountsFor = (item) => active.filter((d) => d.item_id === item.id)
  const saleDiscounts = active.filter((d) => d.item_id === null)
  const pending = sale.items.filter((i) => i.status === 'pending')
  const groups = groupTicketItems(sale.items.filter((i) => i.status !== 'pending'))
  const row = (item, showBatch = false) => (
    <TicketItem key={item.id} item={item} sale={sale} perms={perms} discounts={discountsFor(item)}
      handlers={handlers} busy={busy} batchLabel={showBatch && item.batch ? `Tanda ${item.batch}` : null} />
  )

  return (
    <div className="space-y-4 px-4 py-3">
      {sale.items.length === 0 && <p className="py-8 text-center text-gray-500">Todavía no hay productos.</p>}
      {groups.length > 0 && (
        <section>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Pedido</h3>
          <ul className="divide-y">
            {groups.map((group) => (group.items.length === 1
              ? row(group.items[0], true)
              : <TicketGroup key={group.key} group={group} row={row} discountsFor={discountsFor} />))}
          </ul>
        </section>
      )}
      {pending.length > 0 && (
        <section className="rounded-lg bg-amber-50 p-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-amber-800">Pendientes de confirmar</h3>
          <ul className="divide-y divide-amber-100">{pending.map(row)}</ul>
        </section>
      )}
      <Totals sale={sale} saleDiscounts={saleDiscounts} activeDiscountCount={active.length} busy={busy}
        onRemoveDiscount={handlers.removeDiscount}
        canRemove={['open', 'billing'].includes(sale.status)} />
    </div>
  )
}
