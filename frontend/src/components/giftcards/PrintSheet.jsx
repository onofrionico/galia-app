import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import QRCode from 'qrcode'
import { PRINT_CSS, chunk } from '../vouchers/voucherUtils'
import { printableCards, printableKey } from './giftCardUtils'
import { BAND, BLEED, CARD, GIFT_PRINT_CSS, PAGE, PER_PAGE, cellBox, cropMarks } from './printLayout'

const LOAD_TIMEOUT_MS = 5000

function whenLoaded(img) {
  if (img.complete) return Promise.resolve()
  return new Promise((resolve) => {
    img.addEventListener('load', resolve, { once: true })
    img.addEventListener('error', resolve, { once: true })
  })
}

const mm = (value) => `${value}mm`

const CREAM = '#F5F1EA'
const LIME = '#C5D94A'
const PLUM = '#673B4C'

// Celda de la hoja: el fondo ocupa la tarjeta y su sangrado, y el contenido queda adentro de la línea de corte.
// La franja lima del borde izquierdo también sigue en el sangrado (arriba, abajo y a la izquierda).
function Cell({ index, children }) {
  const box = cellBox(index)
  return (
    <div className="absolute overflow-hidden"
      style={{ left: mm(box.left), top: mm(box.top), width: mm(box.width), height: mm(box.height), backgroundColor: CREAM }}>
      <div className="absolute left-0 top-0 h-full" style={{ width: mm(BLEED + BAND), backgroundColor: LIME }} />
      <div className="absolute" style={{ left: mm(BLEED), top: mm(BLEED), width: mm(CARD.width), height: mm(CARD.height) }}>
        {children}
      </div>
    </div>
  )
}

// Texto de la franja: se lee de abajo hacia arriba, como en las tarjetas impresas de Galia.
function Band({ children }) {
  return (
    <div className="absolute left-0 top-0 flex h-full items-center justify-center" style={{ width: mm(BAND), color: PLUM }}>
      <div className="rotate-180 whitespace-nowrap text-center [writing-mode:vertical-rl]">{children}</div>
    </div>
  )
}

function Line({ className = '' }) {
  return <span className={`inline-block h-[1em] flex-1 border-b ${className}`} style={{ borderColor: PLUM }} />
}

// Frente con el estilo de las tarjetas impresas de Galia: franja lima con la dirección y "Este regalo es para vos!".
// No lleva el monto impreso (se imprime antes de venderla): "Vale por", "Para", "De" y el vencimiento se escriben
// a mano. El QR y el código son los de la app, para cobrar con la tarjeta en caja.
function GiftCardFace({ batch, card, qr }) {
  return (
    <div className="relative h-full" style={{ color: PLUM }}>
      <Band>
        <p className="text-[8.5px] font-medium leading-tight">Te esperamos en Av. Lorenzo Casey 581</p>
        <p className="text-[8.5px] font-medium leading-tight">@galia.cafe</p>
      </Band>
      <div className="absolute flex flex-col" style={{ left: mm(BAND + 4), top: mm(4), bottom: mm(3.5), width: mm(CARD.width - BAND - 4 - 29) }}>
        <h2 className="font-display text-[25px] leading-[1.02]">
          Este regalo<br />es para <span className="font-script text-[27px] normal-case">vos!</span>
        </h2>
        <div className="mt-auto space-y-[2.2mm] text-[10px]">
          <p className="flex items-end gap-1">Para: <Line /> De: <Line /></p>
          <p className="flex items-end gap-1 font-semibold">Vale por: $ <Line /></p>
          <p className="flex items-end gap-1 text-[8px] uppercase tracking-wide">Válido hasta: <Line className="max-w-[18mm]" /></p>
          {batch.terms && <p className="line-clamp-2 text-[7px] leading-tight opacity-80">{batch.terms}</p>}
        </div>
      </div>
      <img src="/brand/flower-lime.png" alt="" className="absolute h-[7mm] w-[7mm]" style={{ right: mm(16), top: mm(3) }} />
      <img src="/brand/flower-lime.png" alt="" className="absolute h-[4mm] w-[4mm]" style={{ right: mm(9), top: mm(5) }} />
      <img src="/brand/flower-lime.png" alt="" className="absolute h-[3mm] w-[3mm]" style={{ right: mm(4), top: mm(2.5) }} />
      <div className="absolute flex w-[25mm] flex-col items-center" style={{ right: mm(3.5), bottom: mm(3.5) }}>
        {qr ? <img src={qr} alt="" className="h-[22mm] w-[22mm]" /> : <div className="h-[22mm] w-[22mm]" />}
        <p className="mt-1 font-mono text-[10px] font-bold tracking-wider">{card.code}</p>
        <p className="truncate text-[7px]">{batch.name}</p>
      </div>
    </div>
  )
}

// Dorso: el logo de Galia sobre crema y la franja lima con "Cafetería & Pastelería".
function BackCard() {
  return (
    <div className="relative h-full">
      <Band><p className="text-[10px] font-medium uppercase tracking-[0.15em]">Cafetería &amp; Pastelería</p></Band>
      <div className="absolute inset-y-0 right-0 flex items-center justify-center" style={{ left: mm(BAND) }}>
        <img src="/brand/logo.png" alt="Galia Café" className="h-[46mm] w-auto" />
      </div>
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
          <Cell key={card.id} index={i}>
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
          <Cell key={card.id} index={i % 2 === 0 ? i + 1 : i - 1}>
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
    Promise.race([Promise.all([...images.map(whenLoaded), document.fonts?.ready]), new Promise((resolve) => setTimeout(resolve, LOAD_TIMEOUT_MS))])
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
