import { useEffect, useMemo, useState } from 'react'
import { dinnerApi } from '../api'
import { money } from '../pricing'
import { cartaSections, menuSteps } from './carta'

// Carta de la noche de la cena con Magnolia Cocina (/magnolia/carta): lo que se sirve, sin reservas ni precios del menú.
const DAYS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']
const MONTHS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
const longDate = (iso) => {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  return `${DAYS[date.getDay()]} ${date.getDate()} de ${MONTHS[date.getMonth()]}`
}

const WHATSAPP_URL = `https://wa.me/5492323344221?text=${encodeURIComponent('¡Hola Galia! Tengo una consulta sobre la cena con Magnolia Cocina.')}`

function Logos({ dark = false }) {
  return (
    <div className="relative flex items-center justify-center gap-4">
      <img src={dark ? '/magnolia/galia-crema.png' : '/magnolia/galia-ciruela.png'} alt="Galia Café" className="h-[26px] w-auto" />
      <span className={`text-base ${dark ? 'text-mg-cream' : 'text-mg-plum'}`} aria-hidden="true">×</span>
      <img src={dark ? '/magnolia/magnolia-cocina-crema.png' : '/magnolia/magnolia-cocina.png'} alt="Magnolia Cocina"
        className="h-11 w-auto -translate-y-[20%]" />
    </div>
  )
}

function Hero({ event }) {
  return (
    <section className="relative overflow-hidden bg-mg-night px-6 pb-10 pt-8 text-mg-cream">
      <img src="/magnolia/magnolia-rama-crema.png" alt="" aria-hidden="true" className="absolute -right-16 -top-10 w-72 rotate-[4deg] opacity-60" />
      <div className="relative flex flex-col gap-5">
        <Logos dark />
        <span className="mt-16 self-start rounded-full border border-mg-mustard px-3.5 py-1.5 text-[11px] tracking-[1.5px] text-mg-mustard">
          CARTA DE LA NOCHE · {longDate(event.event_date).toUpperCase()}
        </span>
        <h1 className="font-headline text-[52px] leading-none">Dos cocinas, una misma mesa</h1>
        <p className="text-[15px] font-light leading-[23px]">Gracias por acompañarnos. Esto es lo que preparamos con Magnolia Cocina para esta noche.</p>
      </div>
    </section>
  )
}

function Nav({ sections }) {
  return (
    <nav aria-label="Secciones de la carta" className="no-scrollbar sticky top-0 z-10 flex gap-2 overflow-x-auto bg-mg-cream/95 px-5 py-3 backdrop-blur">
      {sections.map((s) => (
        <a key={s.slug} href={`#${s.slug}`}
          className="whitespace-nowrap rounded-full bg-mg-plum/10 px-3.5 py-1.5 text-[12px] tracking-[0.4px] text-mg-plum hover:bg-mg-plum hover:text-mg-cream">
          {s.title}
        </a>
      ))}
    </nav>
  )
}

function Dish({ dish }) {
  return (
    <li className="flex flex-col gap-1 border-b-2 border-dotted border-mg-terracotta py-3.5">
      <span className="text-[15px] font-medium leading-snug">{dish.title}</span>
      {dish.detail && <span className="text-[13px] font-light leading-[19px] text-mg-muted">{dish.detail}</span>}
    </li>
  )
}

function Section({ section }) {
  return (
    <section id={section.slug} className="flex scroll-mt-16 flex-col gap-2 px-5 pt-8">
      <h2 className="font-display text-4xl leading-tight">{section.title}</h2>
      {section.note && <p className="text-[13px] font-light text-mg-muted">{section.note}</p>}
      {section.groups.map((group) => (
        <div key={group.title || 'items'} className="flex flex-col">
          {group.title && <span className="mt-3 text-[11px] font-medium tracking-[1px]">{group.title.toUpperCase()}</span>}
          <ul className="border-t-2 border-dotted border-mg-terracotta">
            {group.items.map((dish) => <Dish key={dish.id} dish={dish} />)}
          </ul>
        </div>
      ))}
    </section>
  )
}

function PriceRow({ title, hint, price, tone = 'plum' }) {
  const tones = { plum: 'bg-mg-plum text-mg-cream', lime: 'bg-mg-lime' }
  return (
    <div className="flex items-center justify-between gap-3">
      <div><p className="text-[17px] font-medium">{title}</p><p className="text-xs font-light text-mg-muted">{hint}</p></div>
      <span className={`whitespace-nowrap rounded-full px-3.5 py-1.5 text-[15px] font-bold ${tones[tone]}`}>{price}</span>
    </div>
  )
}

// El precio del menú completo y qué incluye, antes del detalle de los platos.
function MenuPrice({ event }) {
  const steps = menuSteps(event)
  return (
    <section className="px-5 pt-8">
      <div className="flex flex-col gap-3.5 rounded-3xl bg-white p-6">
        <PriceRow title="MENÚ COMPLETO" hint="Por persona" price={money(event.menu_price)} />
        <ul className="flex flex-col gap-1.5 text-[13px]">
          {steps.map((s) => (
            <li key={s.title} className="flex items-baseline gap-2">
              <span className="text-mg-terracotta" aria-hidden="true">✓</span>
              <span>{s.title}{s.detail && <span className="font-light text-mg-muted"> · {s.detail}</span>}</span>
            </li>
          ))}
        </ul>
        {event.pairing_price > 0 && (<>
          <Dotted />
          <PriceRow title="MARIDAJE" hint="Opcional, por persona. Pedíselo a tu mozo." price={`+${money(event.pairing_price)}`} tone="lime" />
        </>)}
        {event.kids_menu_price != null && (<>
          <Dotted />
          <PriceRow title="MENÚ INFANTIL" hint="Por niño: entrada, principal y postre" price={money(event.kids_menu_price)} />
        </>)}
      </div>
    </section>
  )
}

function Dotted() {
  return <div className="border-t-2 border-dotted border-mg-terracotta" />
}

function Footer({ event }) {
  return (
    <footer className="flex flex-col items-center gap-2.5 px-5 pb-16 pt-12 text-center">
      <img src="/magnolia/magnolia-rama-ciruela.png" alt="" aria-hidden="true" className="w-32" />
      <img src="/magnolia/galia-ciruela.png" alt="Galia Café" className="h-[30px] w-auto" />
      <span className="text-[11px] tracking-[3px]">UN LUGAR PARA TODOS</span>
      <span className="text-xs font-light">{event?.address || 'Galia Café Luján'}</span>
      <p className="mt-2 max-w-xs text-[11px] font-light leading-4 text-mg-muted">
        Si tenés alguna alergia o restricción que no nos contaste, avisale a tu mozo antes de pedir.
      </p>
      <a href="/" className="mt-2 text-[11px] underline underline-offset-2">Ver la carta de Galia</a>
    </footer>
  )
}

function Message({ title, children }) {
  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-4 bg-mg-cream px-8 text-center">
      <Logos />
      <h1 className="font-display text-3xl">{title}</h1>
      {children}
    </div>
  )
}

export default function CartaApp() {
  const [state, setState] = useState({ status: 'loading', event: null })

  useEffect(() => {
    dinnerApi.event()
      .then((event) => setState({ status: 'ready', event }))
      .catch(() => setState({ status: 'error', event: null }))
  }, [])

  const sections = useMemo(() => (state.event ? cartaSections(state.event) : []), [state.event])

  if (state.status === 'loading') return <Message title="Cargando la carta…" />
  if (state.status === 'error' || sections.length === 0) {
    return (
      <Message title="No pudimos cargar la carta">
        <p className="text-sm font-light">Pedile la carta a nuestro equipo.</p>
        <a href={WHATSAPP_URL} target="_blank" rel="noreferrer" className="text-xs underline">Escribinos por WhatsApp</a>
      </Message>
    )
  }

  const { event } = state
  return (
    <div className="mx-auto min-h-screen max-w-md bg-mg-cream">
      <Hero event={event} />
      <Nav sections={sections} />
      <main>
        <MenuPrice event={event} />
        {sections.map((s) => <Section key={s.slug} section={s} />)}
      </main>
      <Footer event={event} />
    </div>
  )
}
