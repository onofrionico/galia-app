import { Ban, MessageSquare, Minus, Percent, Plus, Trash2, X } from 'lucide-react'
import { discountLabel, formatMoney, formatQuantity } from '../utils/money'
import { itemActions } from '../utils/permissions'
import { itemButtons } from '../utils/saleLayout'

const BUTTON_ICONS = { remove: Trash2, discount: Percent, cancel: Ban }

// Unidades del renglón pendiente: el − en la última unidad lo saca de la tanda.
function QuantityStepper({ item, busy, onChange }) {
  const quantity = Number(item.quantity)
  const last = quantity <= 1
  const stepClass = 'flex h-8 w-8 items-center justify-center rounded-lg border border-gray-300 bg-white text-gray-700 hover:bg-gray-50 disabled:opacity-40'
  return (
    <div className="flex items-center gap-2 px-1 pb-1">
      <button type="button" disabled={busy} onClick={() => onChange(Math.max(0, quantity - 1))}
        aria-label={last ? `Quitar ${item.product_name}` : `Una unidad menos de ${item.product_name}`}
        className={last ? `${stepClass} text-red-700` : stepClass}>
        {last ? <Trash2 size={16} /> : <Minus size={16} />}
      </button>
      <span className="min-w-[2rem] text-center font-semibold tabular-nums" aria-label="Cantidad">
        {formatQuantity(item.quantity)}
      </span>
      <button type="button" disabled={busy} onClick={() => onChange(quantity + 1)}
        aria-label={`Una unidad más de ${item.product_name}`} className={stepClass}>
        <Plus size={16} />
      </button>
    </div>
  )
}

export default function TicketItem({ item, sale, perms, discounts, handlers, busy, batchLabel = null }) {
  const actions = itemActions(item, sale, perms)
  // Con los +/−, el − de la última unidad ya borra: no hace falta otro tacho.
  const buttons = itemButtons(actions).filter(({ key }) => !(key === 'remove' && actions.quantity))
  const cancelled = item.status === 'cancelled'
  const details = [item.variant_name, ...item.modifiers.map((m) => m.option_name)].filter(Boolean).join(' · ')

  return (
    <li className="py-1.5">
      <div className="flex w-full items-start justify-between gap-2 px-1 py-1">
        {/* Tocar el ítem abre la nota (para la comanda), aunque la tanda ya esté confirmada. */}
        <button type="button" disabled={!actions.note || busy} onClick={() => handlers.note(item)}
          title={actions.note ? (item.note ? 'Cambiar la nota' : 'Agregar una nota') : undefined}
          className={`min-w-0 flex-1 rounded text-left enabled:hover:bg-gray-50 ${cancelled ? 'text-gray-400 line-through' : ''}`}>
          <span className="block break-words font-medium">
            {actions.quantity ? item.product_name : `${formatQuantity(item.quantity)} × ${item.product_name}`}
          </span>
          <span className="block text-xs text-gray-500">{details}</span>
          {batchLabel && <span className="block text-xs text-gray-400">{batchLabel}</span>}
          {item.note ? (
            <span className="flex items-center gap-1 text-xs italic text-gray-600">
              <MessageSquare size={12} className="flex-shrink-0" /> “{item.note}”
            </span>
          ) : actions.note && (
            <span className="flex items-center gap-1 text-xs text-gray-400">
              <MessageSquare size={12} className="flex-shrink-0" /> Agregar nota
            </span>
          )}
        </button>
        <span className="flex flex-shrink-0 items-center gap-1">
          <span className={`whitespace-nowrap ${cancelled ? 'text-gray-400 line-through' : 'font-medium'}`}>
            {formatMoney(item.line_total)}
          </span>
          {buttons.map(({ key, label, danger }) => {
            const Icon = BUTTON_ICONS[key]
            return (
              <button key={key} type="button" aria-label={label} title={label} disabled={busy}
                onClick={() => handlers[key](item)}
                className={`flex h-9 w-9 items-center justify-center rounded-lg border bg-white disabled:opacity-40 ${
                  danger ? 'border-red-300 text-red-700 hover:bg-red-50' : 'border-gray-300 text-gray-700 hover:bg-gray-50'}`}>
                <Icon size={18} />
              </button>
            )
          })}
        </span>
      </div>
      {actions.quantity && (
        <QuantityStepper item={item} busy={busy}
          onChange={(quantity) => (quantity > 0 ? handlers.quantity(item, quantity) : handlers.remove(item))} />
      )}
      {cancelled && <p className="px-1 text-xs text-red-700">Anulado: {item.cancel_reason}</p>}
      {discounts.map((discount) => (
        <div key={discount.id} className="flex items-center justify-between pl-5 pr-1 text-xs text-green-700">
          <span>Descuento {discountLabel(discount)}{discount.reason ? ` · ${discount.reason}` : ''}</span>
          <span className="flex items-center gap-1">
            −{formatMoney(discount.amount)}
            {actions.discount && (
              <button type="button" aria-label="Quitar descuento" disabled={busy}
                onClick={() => handlers.removeDiscount(discount)} className="rounded p-0.5 hover:bg-green-50">
                <X size={12} />
              </button>
            )}
          </span>
        </div>
      ))}
    </li>
  )
}
