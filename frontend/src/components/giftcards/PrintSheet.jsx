import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import QRCode from 'qrcode'
import { PRINT_CSS, chunk } from '../vouchers/voucherUtils'
import { printableCards, printableKey } from './giftCardUtils'
import { BLEED, CARD, GIFT_PRINT_CSS, PAGE, PER_PAGE, cellBox, cropMarks } from './printLayout'

const LOAD_TIMEOUT_MS = 5000

function whenLoaded(img) {
  if (img.complete) return Promise.resolve()
  return new Promise((resolve) => {
    img.addEventListener('load', resolve, { once: true })
    img.addEventListener('error', resolve, { once: true })
  })
}

const mm = (value) => `${value}mm`

// Celda de la hoja: el fondo ocupa la tarjeta y su sangrado, y el contenido queda adentro de la línea de corte.
function Cell({ index, background, children }) {
  const box = cellBox(index)
  return (
    <div className="absolute overflow-hidden"
      style={{ left: mm(box.left), top: mm(box.top), width: mm(box.width), height: mm(box.height), backgroundColor: background }}>
      <div className="absolute" style={{ left: mm(BLEED), top: mm(BLEED), width: mm(CARD.width), height: mm(CARD.height) }}>
        {children}
      </div>
    </div>
  )
}

// La tarjeta no lleva el monto impreso: se imprime antes de venderla y el saldo se carga al cobrarla.
// Tiene un renglón en blanco para escribir a mano el monto que se regala.
// "Gift card" va vertical sobre el borde izquierdo, así el logo queda como lo principal.
// Sin borde: el fondo crema sigue en el sangrado y lo único que marca el corte son las marcas del margen.
function GiftCardFace({ batch, card, qr }) {
  return (
    <div className="flex h-full p-3 text-galia-plum">
      <div className="my-2 mr-2 flex w-5 shrink-0 items-center justify-center border-r border-galia-plum pr-1">
        <p className="rotate-180 whitespace-nowrap font-display text-[14px] font-bold uppercase tracking-[0.25em] [writing-mode:vertical-rl]">
          Gift card
        </p>
      </div>
      <div className="flex min-w-0 flex-1 flex-col justify-between pr-2">
        <div className="text-center">
          <img src="/brand/logo.png" alt="Galia Café" className="mx-auto h-[22mm] w-auto" />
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
      <div className="flex w-[30mm] flex-col items-center justify-between">
        {qr ? <img src={qr} alt="" className="h-[27mm] w-[27mm]" /> : <div className="h-[27mm] w-[27mm]" />}
        <p className="font-mono text-[11px] font-bold tracking-wider">{card.code}</p>
        <p className="text-center text-[8px] leading-tight text-gray-600">Presentá este código en caja. Se usa hasta agotar el saldo.</p>
      </div>
    </div>
  )
}

function BackCard() {
  return (
    <div className="flex h-full items-center justify-center">
      <img src="/brand/logo-nombre.png" alt="Galia Café" className="h-full w-full object-contain" />
    </div>
  )
}

function CropMarks() {
  return cropMarks().map((mark) => (
    <div key={`${mark.x}-${mark.y}-${mark.width}`} className="absolute bg-black"
      style={{
        left: mm(mark.x), top: mm(mark.y),
        width: mark.width ? mm(mark.width) : '0.2mm', height: mark.height ? mm(mark.height) : '0.2mm',
        transform: mark.width ? 'translateY(-0.1mm)' : 'translateX(-0.1mm)',
      }} />
  ))
}

// Una hoja A4 entera. Se dibuja 1 mm más baja que el A4 para que el navegador no agregue una hoja en blanco.
function Sheet({ children }) {
  return (
    <div className="voucher-page relative overflow-hidden bg-white" style={{ width: mm(PAGE.width), height: mm(PAGE.height - 1) }}>
      {children}
    </div>
  )
}

// Los dorsos se acomodan de derecha a izquierda: al dar vuelta la hoja por el lado largo, cada dorso queda detrás
// de su frente. Como los márgenes de los costados son iguales, el sangrado cubre un dorso un poco corrido.
function Pages({ batch, cards, qrs, withBack }) {
  return chunk(cards, PER_PAGE).flatMap((page, index) => {
    const front = (
      <Sheet key={`front-${index}`}>
        {page.map((card, i) => (
          <Cell key={card.id} index={i} background="#F5F1EA">
            <GiftCardFace batch={batch} card={card} qr={qrs[card.id]} />
          </Cell>
        ))}
        <CropMarks />
      </Sheet>
    )
    if (!withBack) return [front]
    const back = (
      <Sheet key={`back-${index}`}>
        {page.map((card, i) => (
          <Cell key={card.id} index={i % 2 === 0 ? i + 1 : i - 1} background="#673B4C">
            <BackCard />
          </Cell>
        ))}
      </Sheet>
    )
    return [front, back]
  })
}

// Hoja imprimible de gift cards (8 por A4, con sangrado y marcas de corte): solo las tarjetas sin habilitar.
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
      <style>{GIFT_PRINT_CSS}</style>
      <div className="space-y-2"><Pages batch={batch} cards={cards} qrs={qrs} withBack={withBack} /></div>
      {createPortal(
        <div id="voucher-print-portal" className="bg-white"><Pages batch={batch} cards={cards} qrs={qrs} withBack={withBack} /></div>,
        document.body,
      )}
    </>
  )
}
