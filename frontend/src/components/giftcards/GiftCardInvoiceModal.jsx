import { useQueryClient } from '@tanstack/react-query'
import InvoiceModal from '../../pos/fiscal/InvoiceModal'
import { ToastProvider } from '../../pos/ui/Toasts'
import giftCardService from '../../services/giftCardService'
import { giftCardKeys } from './giftCardUtils'

// Factura la venta de una gift card con la misma pantalla que una venta del POS.
// Fuera del POS no hay ToastProvider: el modal de facturación lo necesita.
export default function GiftCardInvoiceModal({ cardId, onClose }) {
  const queryClient = useQueryClient()
  const source = {
    key: giftCardKeys.invoicePreview(cardId),
    preview: () => giftCardService.invoicePreview(cardId),
    issue: (customer, _emitterId, options) => giftCardService.invoice(cardId, customer, options),
    onChange: () => queryClient.invalidateQueries({ queryKey: giftCardKeys.all }),
  }
  return (
    <ToastProvider>
      <InvoiceModal source={source} onClose={onClose} />
    </ToastProvider>
  )
}
