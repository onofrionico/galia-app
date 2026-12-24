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
// La franja lima de abajo también sigue en el sangrado (abajo y a los costados).
function Cell({ index, children }) {
  const box = cellBox(index)
  return (
    <div className="absolute overflow-hidden"
      style={{ left: mm(box.left), top: mm(box.top), width: mm(box.width), height: mm(box.height), backgroundColor: CREAM }}>
      <div className="absolute bottom-0 left-0 w-full" style={{ height: mm(BLEED + BAND), backgroundColor: LIME }} />
      <div className="absolute" style={{ left: mm(BLEED), top: mm(BLEED), width: mm(CARD.width), height: mm(CARD.height) }}>
        {children}
      </div>
    </div>
  )
}

// El texto va centrado en la franja de la tarjeta ya recortada: en la vista previa la franja se ve 3 mm más alta
// por el sangrado de abajo, que se va con el corte. Letra grande, como en las tarjetas impresas.
function Band({ children }) {
  return (
    <div className="absolute bottom-0 left-0 flex w-full items-center justify-center gap-[4mm] whitespace-nowrap font-geometric"
      style={{ height: mm(BAND), color: PLUM }}>
      {children}
    </div>
  )
}

function Line({ className = '' }) {
  return <span className={`inline-block h-[1em] flex-1 border-b ${className}`} style={{ borderColor: PLUM }} />
}

// Frente con el estilo de las tarjetas impresas de Galia: "Este regalo es para vos!", renglones para escribir a mano
// y la franja lima de abajo con la dirección. No lleva el monto impreso (se imprime antes de venderla).
// A la derecha, la taza con la flor lima y las florcitas (como en la tarjeta impresa), arriba del QR y el código,
// que son los de la app para cobrarla en caja.
function GiftCardFace({ batch, card, qr }) {
  return (
    <div className="relative h-full font-geometric" style={{ color: PLUM }}>
      <div className="absolute flex flex-col" style={{ left: mm(4.5), top: mm(4), bottom: mm(BAND + 3), right: mm(30) }}>
        <h2 className="font-display text-[25px] leading-[1.05]">
          Este regalo<br />es para <span className="font-script text-[28px] font-semibold">vos!</span>
          <img src="/brand/flower-lime.png" alt="" className="ml-[1.5mm] inline-block h-[5mm] w-[5mm] align-middle" />
        </h2>
        <div className="mt-auto space-y-[2mm] text-[11px]">
          <p className="flex items-end gap-1">Para: <Line /> De: <Line /></p>
          <p className="flex items-end gap-1">Vale por: $ <Line /></p>
          <p className="flex items-end gap-1 text-[8.5px] uppercase">Válido hasta: <Line className="max-w-[6mm] flex-none w-[6mm]" />/<Line className="max-w-[6mm] flex-none w-[6mm]" />/<Line className="max-w-[8mm] flex-none w-[8mm]" /></p>
          {batch.terms && <p className="line-clamp-2 text-[6.5px] leading-tight opacity-80">{batch.terms}</p>}
        </div>
      </div>
      <div className="absolute flex w-[24mm] flex-col items-center" style={{ right: mm(3.5), top: mm(3), bottom: mm(BAND + 2) }}>
        <div className="relative h-[17mm] w-full">
          <img src="/brand/taza-flor-lima.png" alt="" className="absolute bottom-0 left-1/2 h-[16mm] w-auto -translate-x-1/2" />
          <img src="/brand/flower-lime.png" alt="" className="absolute right-[1mm] top-0 h-[3mm] w-[3mm]" />
          <img src="/brand/flower-lime.png" alt="" className="absolute right-[3.5mm] top-[6mm] h-[2.5mm] w-[2.5mm]" />
          <img src="/brand/flower-lime.png" alt="" className="absolute left-[1.5mm] top-[3mm] h-[2.5mm] w-[2.5mm]" />
        </div>
        <div className="mt-auto flex flex-col items-center">
          {qr ? <img src={qr} alt="" className="h-[16mm] w-[16mm]" /> : <div className="h-[16mm] w-[16mm]" />}
          <p className="mt-[0.8mm] font-mono text-[9px] font-bold tracking-wider">{card.code}</p>
          <p className="max-w-[24mm] truncate text-[7px]">{batch.name}</p>
        </div>
      </div>
      <Band>
        <span className="text-[12px] leading-none">Te esperamos en: Av. Lorenzo Casey 581</span>
        <span className="text-[12px] leading-none">@galia.cafe</span>
      </Band>
    </div>
  )
}

// Dorso: el logo de Galia sobre crema y la franja lima de abajo con "Cafetería & Pastelería".
function BackCard() {
  return (
    <div className="relative h-full">
      <div className="absolute inset-x-0 top-0 flex items-center justify-center" style={{ bottom: mm(BAND) }}>
        <img src="/brand/logo.png" alt="Galia Café" className="h-[40mm] w-auto" />
      </div>
      <Band><span className="text-[14px] uppercase leading-none tracking-[0.15em]">Cafetería &amp; Pastelería</span></Band>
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
