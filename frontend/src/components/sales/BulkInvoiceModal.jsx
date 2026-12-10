import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { posFiscalApi } from '@/pos/api/posApi'
import { posKeys } from '@/pos/hooks/keys'
import Modal from '@/pos/ui/Modal'
import { btn } from '@/pos/ui/buttons'
import { formatMoney } from '@/pos/utils/money'
import { invoiceSalesInBulk } from './billing'

// Facturar varias ventas juntas: consumidor final, sin imprimir, de a una. Muestra el resultado de cada una.
export default function BulkInvoiceModal({ sales, onClose, onDone }) {
  const queryClient = useQueryClient()
  const [progress, setProgress] = useState(null)
  const [results, setResults] = useState(null)
  const amount = sales.reduce((sum, s) => sum + Number(s.factura?.amount_left ?? 0), 0)
  const running = progress !== null && results === null

  const start = async () => {
    setProgress(0)
    const done = await invoiceSalesInBulk(sales, posFiscalApi, (count) => setProgress(count))
    queryClient.invalidateQueries({ queryKey: posKeys.fiscal })
    setResults(done)
    onDone?.()
  }

  const close = () => { if (!running) onClose() }
  const day = (fecha) => new Date(`${fecha}T12:00:00`).toLocaleDateString('es-AR')
  const place = (sale) => (sale.mesa && sale.sala ? `${sale.mesa} - ${sale.sala}` : sale.mesa || sale.tipo_venta)

  if (results) {
    const ok = results.filter((r) => r.ok).length
    return (
      <Modal title="Facturación masiva" onClose={close}
        footer={<button type="button" className={btn('primary', 'w-full')} onClick={close}>Listo</button>}>
        <p className="mb-3 font-medium">{ok} de {results.length} ventas facturadas.</p>
        <ul className="space-y-2 text-sm">
          {results.map(({ sale, ok: success, labels, error }) => (
            <li key={sale.id} className={`rounded-lg p-2 ${success ? 'bg-green-50' : 'bg-red-50'}`}>
              <span className="font-medium">{day(sale.fecha)} · {place(sale)} · {formatMoney(sale.total)}</span>
              <span className="block">{success ? labels.join(', ') : error}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-gray-500">No se imprimieron: se reimprimen desde Finanzas → Comprobantes.</p>
      </Modal>
    )
  }

  return (
    <Modal title="Facturación masiva" onClose={close}
      footer={(
        <div className="flex gap-2">
          <button type="button" className={btn('secondary', 'flex-1')} onClick={close} disabled={running}>Cancelar</button>
          <button type="button" className={btn('primary', 'flex-1')} onClick={start} disabled={running}>
            {running ? `Facturando ${progress} de ${sales.length}…` : `Facturar ${sales.length}`}
          </button>
        </div>
      )}>
      <div className="space-y-2 text-sm">
        <p>Se van a emitir las facturas de <strong>{sales.length} ventas</strong> por {formatMoney(amount)}, a
          {' '}<strong>consumidor final</strong> y con la fecha de hoy.</p>
        <p className="text-gray-600">No se imprimen. Si una venta supera el monto desde el que hay que identificar al
          cliente, queda sin facturar: facturala sola con el botón de la fila.</p>
        {running && <p className="text-gray-600">No cierres esta ventana hasta que termine.</p>}
      </div>
    </Modal>
  )
}
