// Facturación desde Ventas: estado de cada venta y facturación masiva. Funciones puras (sin React).
import { errorMessage } from '@/pos/utils/errors'

export const BILLING = {
  invoiced: { label: 'Facturada', className: 'bg-green-100 text-green-800' },
  partial: { label: 'Facturada en parte', className: 'bg-amber-100 text-amber-900' },
  not_invoiced: { label: 'Sin facturar', className: 'bg-red-100 text-red-800' },
  pending: { label: 'Sin confirmar', className: 'bg-amber-100 text-amber-900' },
  external: { label: 'Factura otro sistema', className: 'bg-gray-100 text-gray-600' },
}

// Se puede facturar una venta del POS cerrada a la que le queda algo por facturar.
export const canInvoice = (sale) =>
  Boolean(sale?.pos_sale_id) && sale.estado === 'Cerrada'
  && ['not_invoiced', 'partial'].includes(sale.factura?.status)

// Factura cada venta como consumidor final, sin imprimir, de a una (ARCA numera en orden por razón social).
// Una venta con pagos para varias razones sociales lleva una factura por cada una.
// Si una factura queda sin confirmar se corta: las siguientes de esa razón social no se pueden emitir
// hasta verificarla, y las que faltan quedan como 'skipped'.
export async function invoiceSalesInBulk(sales, fiscalApi, onProgress) {
  const results = []
  let stopped = false
  for (const sale of sales) {
    if (stopped) {
      results.push({ sale, ok: false, skipped: true, labels: [], error: 'No se intentó: había una factura sin confirmar' })
      continue
    }
    const labels = []
    let error = null
    try {
      const preview = await fiscalApi.preview(sale.pos_sale_id)
      const groups = preview.groups ?? []
      if (!groups.length) error = 'No queda nada para facturar'
      for (const group of groups) {
        const invoice = await fiscalApi.issue(sale.pos_sale_id, null, group.emitter_id, { print: false })
        if (invoice.status !== 'authorized') {
          error = 'Quedó sin confirmar con ARCA: verificala en Comprobantes'
          stopped = true
          break
        }
        labels.push(invoice.label)
      }
    } catch (err) {
      error = errorMessage(err)
    }
    results.push({ sale, ok: !error, labels, error })
    onProgress?.(results.length, sales.length)
  }
  return results
}
