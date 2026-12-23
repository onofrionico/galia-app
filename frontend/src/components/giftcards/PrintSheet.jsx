import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import QRCode from 'qrcode'
import { PRINT_CSS, chunk } from '../vouchers/voucherUtils'
import { printableCards, printableKey } from './giftCardUtils'

const PER_PAGE = 8
const LOAD_TIMEOUT_MS = 5000

function whenLoaded(img) {
  if (img.complete) return Promise.resolve()
  return new Promise((resolve) => {
    img.addEventListener('load', resolve, { once: true })
    img.addEventListener('error', resolve, { once: true })
  })
}

// La tarjeta no lleva el monto impreso: se imprime antes de venderla y el saldo se carga al cobrarla.
// Tiene un renglón en blanco para escribir a mano el monto que se regala.
// "Gift card" va vertical sobre el borde izquierdo, así el logo queda como lo principal.
function GiftCardFace({ batch, card, qr }) {
  return (
    <div className="flex h-[68mm] overflow-hidden border border-dashed border-gray-400 bg-galia-cream p-3 text-galia-plum">
      <div className="my-2 mr-2 flex w-5 shrink-0 items-center justify-center border-r border-galia-plum pr-1">
        <p className="rotate-180 whitespace-nowrap font-display text-[15px] font-bold uppercase tracking-[0.25em] [writing-mode:vertical-rl]">
          Gift card
        </p>
      </div>
      <div className="flex min-w-0 flex-1 flex-col justify-between pr-2">
        <div className="text-center">
          <img src="/brand/logo.png" alt="Galia Café" className="mx-auto h-24 w-auto" />
          <p className="truncate text-xs font-medium">{batch.name}</p>
        </div>
        <div className="flex items-end gap-1 px-1">
          <span className="text-xs font-semibold">Monto $</span>
          <span className="h-5 flex-1 border-b border-galia-plum" />
        </div>
        <div>
          {batch.terms && <p className="line-clamp-3 text-[9px] leading-tight text-gray-700">{batch.terms}</p>}
        </div>
      </div>
      <div className="flex w-[34mm] flex-col items-center justify-between">
        {qr ? <img src={qr} alt="" className="h-[30mm] w-[30mm]" /> : <div className="h-[30mm] w-[30mm]" />}
        <p className="font-mono text-[11px] font-bold tracking-wider">{card.code}</p>
        <p className="text-center text-[8px] leading-tight text-gray-600">Presentá este código en caja. Se usa hasta agotar el saldo.</p>
      </div>
    </div>
  )
}

function BackCard() {
  return (
    <div className="flex h-[68mm] items-center justify-center overflow-hidden border border-dashed border-gray-400"
      style={{ backgroundColor: '#673B4C', direction: 'ltr' }}>
      <img src="/brand/logo-nombre.png" alt="Galia Café" className="h-full w-full object-contain" />
    </div>
  )
}

function Pages({ batch, cards, qrs, withBack }) {
  return chunk(cards, PER_PAGE).flatMap((page, index) => {
    const front = (
      <div key={`front-${index}`} className="voucher-page grid grid-cols-2 gap-0">
        {page.map((card) => <GiftCardFace key={card.id} batch={batch} card={card} qr={qrs[card.id]} />)}
      </div>
    )
    if (!withBack) return [front]
    const back = (
      <div key={`back-${index}`} className="voucher-page grid grid-cols-2 gap-0" style={{ direction: 'rtl' }}>
        {page.map((card) => <BackCard key={card.id} />)}
      </div>
    )
    return [front, back]
  })
}

// Hoja imprimible de gift cards (8 por A4), igual que la de vouchers: solo las tarjetas sin habilitar.
// Reusa el portal y el CSS de impresión de vouchers; nunca se muestran las dos hojas a la vez.
export default function PrintSheet({ batch, onReady, withBack = true }) {
  const cards = printableCards(batch)
  const readyKey = printableKey(batch, withBack)
  const idsKey = cards.map((card) => card.id).join(',')
  const [qrs, setQrs] = useState({})

  useEffect(() => {
    let cancelled = false
    setQrs({})
    Promise.all(cards.map(async (card) => [card.id, await QRCode.toDataURL(card.code_raw, { margin: 0, width: 220 })]))
      .then((pairs) => { if (!cancelled) setQrs(Object.fromEntries(pairs)) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idsKey])

  useEffect(() => {
    if (cards.length === 0 || !cards.every((card) => qrs[card.id])) return undefined
    let cancelled = false
    const images = [...document.querySelectorAll('#voucher-print-portal img')]
    Promise.race([Promise.all(images.map(whenLoaded)), new Promise((resolve) => setTimeout(resolve, LOAD_TIMEOUT_MS))])
      .then(() => { if (!cancelled) onReady?.(readyKey) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qrs, readyKey])

  if (cards.length === 0) return <p className="text-sm text-gray-500">No hay tarjetas sin habilitar para imprimir.</p>

  return (
    <>
      <style>{PRINT_CSS}</style>
      <div className="bg-white"><Pages batch={batch} cards={cards} qrs={qrs} withBack={withBack} /></div>
      {createPortal(
        <div id="voucher-print-portal" className="bg-white"><Pages batch={batch} cards={cards} qrs={qrs} withBack={withBack} /></div>,
        document.body,
      )}
    </>
  )
}
