import { useQuery } from '@tanstack/react-query'
import giftCardService from '../../services/giftCardService'
import { formatMoney } from '../../pos/utils/money'
import { dateTime } from '../loyalty/shared'
import { formatExpiry } from '../vouchers/voucherUtils'
import { MOVEMENT_LABEL, giftCardKeys } from './giftCardUtils'

// Historial de una tarjeta: la carga al venderla y cada consumo (o consumo anulado).
export default function CardMovements({ cardId }) {
  const { data: card } = useQuery({ queryKey: giftCardKeys.card(cardId), queryFn: () => giftCardService.getCard(cardId) })
  if (!card) return <p className="text-sm text-gray-500">Cargando…</p>
  if (card.movements.length === 0) return <p className="text-sm text-gray-500">Sin movimientos.</p>
  return (
    <table className="w-full text-xs">
      <thead><tr className="text-left text-gray-500"><th className="py-1">Fecha</th><th>Movimiento</th><th>Monto</th><th>Venta</th><th>Usuario</th></tr></thead>
      <tbody>
        {card.movements.map((m) => (
          <tr key={m.id} className="border-t">
            <td className="py-1">{dateTime(m.created_at)}</td>
            <td>{MOVEMENT_LABEL[m.kind] ?? m.kind}</td>
            <td className={m.amount < 0 ? 'text-red-700' : 'text-green-700'}>{formatMoney(m.amount)}</td>
            <td>{m.sale_number ? `#${m.sale_number} · ${formatExpiry(m.sale_date)}` : '—'}</td>
            <td>{m.user ?? '—'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
