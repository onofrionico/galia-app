import { useEffect, useRef } from 'react'

// Aviso de Mis cafecitos al abrir la carta, con el diseño del flyer "Cafecitos Galia":
// fondo ciruela, logo crema, título grande, la máquina de espresso con flores y la pastilla lima.
export default function CafecitosPromo({ onClose, onRegister }) {
  const registerRef = useRef(null)

  useEffect(() => {
    const previous = document.activeElement
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    registerRef.current?.focus()
    return () => {
      document.body.style.overflow = previousOverflow
      if (previous && typeof previous.focus === 'function') previous.focus()
    }
  }, [])

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div onClick={onClose} className="fixed inset-0 z-50 flex items-center justify-center bg-plum-dark/70 p-4 backdrop-blur-sm">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="cafecitos-promo-title"
        onClick={(e) => e.stopPropagation()}
        className="relative flex max-h-full w-full max-w-sm flex-col overflow-y-auto rounded-3xl bg-mg-plum px-6 pb-6 pt-5 text-[#F9F9F9] shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4 pr-8">
          <img src="/magnolia/galia-crema.png" alt="Galia Café" className="h-12 w-auto" />
          <p className="pt-1 text-right text-[11px] font-light uppercase leading-snug tracking-[0.25em] text-[#EFE9DC]">
            Un lugar<br />para todos
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Cerrar"
          className="absolute right-3 top-3 flex h-9 w-9 items-center justify-center rounded-full text-2xl leading-none text-[#EFE9DC] hover:bg-white/10"
        >
          ×
        </button>

        <h2 id="cafecitos-promo-title" className="mt-5 font-headline text-6xl uppercase leading-none">Cafecitos</h2>
        <p className="mt-2 text-lg font-light">Tomá un cafecito con nosotros.</p>
        <p className="mt-2 text-sm text-[#EFE9DC]">
          Cada compra en Galia suma cafecitos. Juntalos y canjealos por premios en la caja.
        </p>

        <img src="/brand/cafecitos-espresso.svg" alt="" aria-hidden="true" className="mx-auto my-2 w-full max-w-[16rem]" />

        <a
          ref={registerRef}
          href="/cafecitos"
          onClick={onRegister}
          className="block rounded-full bg-[#DDD61F] px-6 py-3 text-center text-lg font-medium text-mg-plum hover:brightness-95"
        >
          Registrate en Mis cafecitos
        </a>
        <button type="button" onClick={onClose} className="mt-3 py-2 text-center text-[#EFE9DC] underline">
          Ver la carta
        </button>
      </div>
    </div>
  )
}
