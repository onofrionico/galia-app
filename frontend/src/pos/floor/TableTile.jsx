import { formatMoney } from '../utils/money'
import { readyCount, tableStatus, tableSummary, tileLabel } from '../utils/floor'
import { elapsedLabel } from '../utils/time'
import { TABLE_STATUS_STYLES } from './tableStyles'

export default function TableTile({ table, scale, selected, picking, now, onClick, dimmed = false }) {
  const status = tableStatus(table)
  const summary = tableSummary(table)
  const disabled = picking && status !== 'free'
  const ring = selected ? 'ring-4 ring-galia-plum/60' : picking && status === 'free' ? 'ring-4 ring-galia-lime' : ''

  return (
    <button type="button" onClick={onClick} disabled={disabled}
      aria-label={`${table.label}${status === 'free' ? ', libre' : `, ${formatMoney(summary.total)}`}`}
      className={`absolute flex flex-col justify-between overflow-hidden rounded-lg border-2 p-1.5 text-left text-xs shadow-sm transition ${TABLE_STATUS_STYLES[status]} ${ring} ${disabled || dimmed ? 'opacity-40' : ''}`}
      style={{ left: table.pos_x * scale, top: table.pos_y * scale, width: table.width * scale, height: table.height * scale }}>
      <span className="flex w-full items-center justify-between gap-1 text-sm font-semibold">
        <span className="truncate">{tileLabel(table)}</span>
        {summary.count > 1 && (
          <span className="whitespace-nowrap rounded-full bg-galia-plum px-1.5 text-[10px] text-galia-cream">{summary.count} cuentas</span>
        )}
      </span>
      {status !== 'free' && (
        <span className="w-full leading-tight">
          <span className="block font-semibold">{formatMoney(summary.total)}</span>
          <span className="block truncate">{summary.waiter}</span>
          <span className="block">{elapsedLabel(summary.openedAt, now)}</span>
        </span>
      )}
      {readyCount(table) > 0 && (
        <span className="absolute bottom-1 right-1 rounded-full bg-emerald-600 px-1.5 text-[10px] font-semibold text-white">Para retirar</span>
      )}
    </button>
  )
}
