import { useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { posApi, posMpApi, posPrintApi } from '../api/posApi'
import { posKeys } from '../hooks/keys'
import { useMainRegister } from '../hooks/useCash'
import { useLookup } from '../hooks/usePosQueries'
import { usePosPermissions } from '../hooks/usePosPermissions'
import { useSaleMutation } from '../hooks/useSaleMutation'
import Modal from '../ui/Modal'
import { useModalPresentation } from '../ui/ModalPresentation'
import { btn } from '../ui/buttons'
import { useToast } from '../ui/Toasts'
import { changeFor, quickTenders } from '../utils/change'
import { errorMessage } from '../utils/errors'
import { newRequestId } from '../utils/ids'
import { applyKey } from '../utils/keypad'
import { amountToText, formatMoney, parseAmount } from '../utils/money'
import InvoiceModal from '../fiscal/InvoiceModal'
import PointWait from '../mercadopago/PointWait'
import CancelReasonModal from './CancelReasonModal'
import NumericKeypad from './NumericKeypad'
import CustomerSearchModal from '../loyalty/CustomerSearchModal'
import { saleTitle } from './AddProductsModal'
import { suggestedAmount } from '../../components/giftcards/giftCardUtils'

const inputClass = (focused) =>
  `mt-1 w-full rounded-lg border px-3 py-2 text-2xl ${focused ? 'border-galia-plum ring-2 ring-galia-plum/30' : 'border-gray-300'}`

export default function PaymentModal({ sale, onClose, onSaleClosed }) {
  const perms = usePosPermissions()
  const toast = useToast()
  const { data: methods = [] } = useLookup('payment-methods')
  const [methodId, setMethodId] = useState(null)
  const [amountText, setAmountText] = useState(amountToText(sale.balance))
  const [tenderedText, setTenderedText] = useState('')
  const [field, setField] = useState('amount')
  const [fresh, setFresh] = useState(true)
  const [error, setError] = useState('')
  const [invoicing, setInvoicing] = useState(false)
  const [closedChange, setClosedChange] = useState(null)
  const [cancelling, setCancelling] = useState(null)
  const [pointOrderId, setPointOrderId] = useState(sale.point_order?.id ?? null)
  const [sendingPoint, setSendingPoint] = useState(false)
  const [pickingCustomer, setPickingCustomer] = useState(false)
  const [giftCode, setGiftCode] = useState('')
  const [giftCard, setGiftCard] = useState(null)
  const [checkingGift, setCheckingGift] = useState(false)
  const { data: pointConfig } = useQuery({
    queryKey: posKeys.mpPointConfig, queryFn: posMpApi.pointConfig, staleTime: 60_000, retry: false,
  })
  const requestId = useRef(newRequestId())
  const { run, busy } = useSaleMutation()
  const { register, isLoading: registerLoading, isError: registerError } = useMainRegister()
  const withoutCash = !registerLoading && !registerError && !register?.open_session
  // En el celular se usa el teclado del teléfono (los campos tienen inputMode="decimal").
  const showKeypad = useModalPresentation() !== 'sheet'

  const method = methods.find((m) => m.id === methodId) ?? methods[0] ?? null
  const isCash = method?.kind === 'cash'
  const isGift = Boolean(method?.is_gift_card)
  const isPoint = Boolean(pointConfig?.enabled && method && method.id === pointConfig.payment_method_id)
  const amount = parseAmount(amountText)
  const tendered = parseAmount(tenderedText)
  const change = isCash ? changeFor(amount, tendered) : null
  const payments = sale.payments.filter((p) => p.is_active)

  const focusField = (name) => {
    setField(name)
    setFresh(true)
  }

  const onKey = (key) => {
    const setter = field === 'amount' ? setAmountText : setTenderedText
    setter((text) => applyKey(text, key, fresh))
    setFresh(false)
    setError('')
  }

  const resetForNext = (updated) => {
    setAmountText(amountToText(updated.balance))
    setTenderedText('')
    setField('amount')
    setFresh(true)
    setGiftCode('')
    setGiftCard(null)
  }

  // Consulta el saldo de la gift card y propone usar lo que alcance, sin pasar el saldo de la venta.
  const checkGiftCard = async () => {
    if (!giftCode.trim()) return setError('Ingresá el código de la gift card')
    setError('')
    setCheckingGift(true)
    try {
      const card = await posApi.lookupGiftCard(giftCode)
      setGiftCard(card)
      if (card.status === 'active') setAmountText(amountToText(suggestedAmount(card.balance, sale.balance)))
    } catch (err) {
      setGiftCard(null)
      setError(errorMessage(err))
    } finally {
      setCheckingGift(false)
    }
  }

  const submit = async () => {
    if (!method) return setError('Elegí un medio de pago')
    if (!(amount > 0)) return setError('Indicá el monto')
    if (amount > sale.balance) return setError(`El monto no puede superar el saldo (${formatMoney(sale.balance)})`)
    if (isCash && tenderedText && !(tendered >= amount)) return setError('Lo recibido no alcanza para el monto')
    setError('')
    if (isPoint) return sendToPoint()
    if (isGift && !giftCode.trim()) return setError('Ingresá el código de la gift card')
    const body = { payment_method_id: method.id, amount, client_request_id: requestId.current }
    if (isCash && tenderedText) body.tendered = tendered
    const result = isGift
      ? await run(sale.id, () => posApi.payWithGiftCard(sale.id, { code: giftCode, amount, client_request_id: requestId.current }))
      : await run(sale.id, () => posApi.addPayment(sale.id, body))
    if (!result) return // el id se conserva: un reintento no duplica el pago
    requestId.current = newRequestId()
    if (result.status === 'closed') {
      const last = result.payments.filter((p) => p.is_active).at(-1)
      setClosedChange(last?.change ?? 0)
      return
    }
    resetForNext(result)
  }

  const sendToPoint = async () => {
    setSendingPoint(true)
    try {
      const order = await posMpApi.startPoint(sale.id, amount)
      if (order.status === 'failed') setError(order.error)
      else setPointOrderId(order.id)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSendingPoint(false)
    }
  }

  const pointDone = async (order) => {
    setPointOrderId(null)
    if (order.status !== 'approved') return
    try {
      const updated = await posApi.getSale(sale.id)
      if (updated.status === 'closed') setClosedChange(0)
      else resetForNext(updated)
    } catch {
      onClose()
    }
  }

  const cancelPayment = async (body) => {
    const result = await run(sale.id, () => posApi.cancelPayment(cancelling.id, body))
    if (result) {
      setCancelling(null)
      resetForNext(result)
    }
  }

  if (closedChange !== null) {
    if (invoicing) return <InvoiceModal saleId={sale.id} onClose={onSaleClosed} />
    return (
      <Modal title="Venta cerrada" onClose={onSaleClosed} size="sm"
        footer={(
          <div className={`grid gap-2 ${perms.pos ? 'grid-cols-3' : 'grid-cols-2'}`}>
            <button type="button" className={btn('secondary')} onClick={() => posPrintApi.printReceipt(sale.id)
              .then(() => toast.success('Ticket enviado a imprimir'))
              .catch((printError) => toast.error(errorMessage(printError)))}>Imprimir ticket</button>
            {perms.pos && !sale.is_practice && (
              <button type="button" className={btn('secondary')} onClick={() => setInvoicing(true)}>Facturar</button>
            )}
            <button type="button" className={btn('primary')} onClick={onSaleClosed}>Listo</button>
          </div>
        )}>
        <div className="py-6 text-center">
          {closedChange > 0 ? (
            <>
              <p className="text-gray-600">Vuelto</p>
              <p className="text-4xl font-bold text-green-700">{formatMoney(closedChange)}</p>
            </>
          ) : (
            <p className="text-lg">Cobro completo.</p>
          )}
        </div>
      </Modal>
    )
  }

  if (pointOrderId) {
    return (
      <Modal title={`Cobrar ${saleTitle(sale)} · Point`} onClose={onClose} size="sm">
        <PointWait orderId={pointOrderId} saleId={sale.id} onDone={pointDone} />
      </Modal>
    )
  }

  return (
    <Modal title={`Cobrar ${saleTitle(sale)}`} onClose={onClose} size="lg">
      {withoutCash && !isGift && (
        <p className="mb-4 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          No hay caja abierta: este pago queda sin caja.
        </p>
      )}
      {perms.loyalty && !sale.customer && !sale.is_practice && (
        <div className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-dashed border-galia-plum/40 px-3 py-2">
          <span className="text-sm">¿Cliente con cafecitos? <span className="text-gray-500">(opcional)</span></span>
          <button type="button" className={btn('secondary')} onClick={() => setPickingCustomer(true)}>Buscar cliente</button>
        </div>
      )}
      {pickingCustomer && <CustomerSearchModal sale={sale} onClose={() => setPickingCustomer(false)} />}
      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <dl className="space-y-1 text-sm">
            <div className="flex justify-between"><dt>Total</dt><dd>{formatMoney(sale.total)}</dd></div>
            {payments.map((payment) => (
              <div key={payment.id} className="flex items-center justify-between text-gray-700">
                <dt>{payment.method_name}</dt>
                <dd className="flex items-center gap-1">
                  {formatMoney(payment.amount)}
                  {perms.cancel && (
                    <button type="button" aria-label={`Anular pago de ${payment.method_name}`}
                      onClick={() => setCancelling(payment)} className="rounded p-1 text-red-700 hover:bg-red-50">
                      <X size={14} />
                    </button>
                  )}
                </dd>
              </div>
            ))}
            <div className="flex justify-between border-t pt-2 text-lg font-semibold text-galia-plum">
              <dt>Saldo</dt><dd>{formatMoney(sale.balance)}</dd>
            </div>
          </dl>
          <p className="mt-5 text-sm font-medium text-gray-700">Medio de pago</p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {methods.map((m) => (
              <button key={m.id} type="button" onClick={() => { setMethodId(m.id); setGiftCard(null); setError('') }}
                className={btn(m.id === method?.id ? 'primary' : 'secondary')}>
                {m.name}
              </button>
            ))}
          </div>
        </div>

        <div>
          {isGift && (
            <div className="mb-3">
              <label className="block text-sm font-medium text-gray-700">
                Código de la gift card
                <div className="mt-1 flex gap-2">
                  <input value={giftCode} autoCapitalize="characters" placeholder="GIFT-XXXXX-XXXXX"
                    onChange={(e) => { setGiftCode(e.target.value); setGiftCard(null) }}
                    onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); checkGiftCard() } }}
                    className="w-full rounded-lg border border-gray-300 px-3 py-2 font-mono text-lg" />
                  <button type="button" className={btn('secondary')} disabled={checkingGift} onClick={checkGiftCard}>Ver saldo</button>
                </div>
              </label>
              {giftCard && (
                <p className="mt-2 text-sm text-gray-700">
                  {giftCard.status === 'active'
                    ? <>Saldo de la tarjeta: <span className="font-semibold">{formatMoney(giftCard.balance)}</span>
                      {giftCard.balance < sale.balance ? ' · el resto se cobra con otro medio' : ''}</>
                    : <span className="text-red-700">Esta tarjeta no se puede usar ({giftCard.status === 'inactive' ? 'sin habilitar'
                      : giftCard.status === 'depleted' ? 'sin saldo' : giftCard.status === 'expired' ? 'vencida' : 'anulada'}).</span>}
                </p>
              )}
            </div>
          )}
          <label className="block text-sm font-medium text-gray-700">
            Monto a aplicar
            <input inputMode="decimal" value={amountText} onFocus={() => focusField('amount')}
              onChange={(e) => { setAmountText(e.target.value); setFresh(false) }} className={inputClass(field === 'amount')} />
          </label>
          {isCash && (
            <>
              <label className="mt-3 block text-sm font-medium text-gray-700">
                Recibido
                <input inputMode="decimal" value={tenderedText} onFocus={() => focusField('tendered')}
                  onChange={(e) => { setTenderedText(e.target.value); setFresh(false) }}
                  className={inputClass(field === 'tendered')} />
              </label>
              <div className="mt-2 flex flex-wrap gap-2">
                {quickTenders(amount).map((value, index) => (
                  <button key={value} type="button" className={btn('secondary', 'min-h-[36px] px-3 text-sm')}
                    onClick={() => { setTenderedText(amountToText(value)); setField('tendered'); setFresh(true) }}>
                    {index === 0 ? 'Justo' : formatMoney(value)}
                  </button>
                ))}
              </div>
              <p className="mt-3 flex justify-between text-lg text-green-700">
                <span>Vuelto</span><span className="font-semibold">{change === null ? '—' : formatMoney(change)}</span>
              </p>
            </>
          )}
          {showKeypad && <div className="mt-3"><NumericKeypad onKey={onKey} /></div>}
          {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
          <button type="button" className={btn('primary', 'mt-3 w-full text-lg')} disabled={busy || sendingPoint} onClick={submit}>
            {isPoint ? 'Enviar al Point' : amount >= sale.balance ? 'Registrar pago y cerrar' : 'Registrar pago'}
          </button>
        </div>
      </div>

      {cancelling && (
        <CancelReasonModal title={`Anular pago de ${formatMoney(cancelling.amount)}`} busy={busy}
          refundable={Boolean(cancelling.refundable_mp)}
          onClose={() => setCancelling(null)} onConfirm={cancelPayment} />
      )}
    </Modal>
  )
}
