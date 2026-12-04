import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, dinnerApi } from './api'
import { emptyGuest, keepRequestId, newRequestId, resizeGuests, returnScreen, slotFree, toPayload, validate } from './form'
import { estimate, money } from './pricing'

const DAYS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']
const MONTHS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
const SHORT_DAYS = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb']
const POLL_MS = 3000
const POLL_TRIES = 10

function parseDate(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}
const longDate = (iso) => { const d = parseDate(iso); return `${DAYS[d.getDay()]} ${d.getDate()} de ${MONTHS[d.getMonth()]}` }
const shortDate = (iso) => { const d = parseDate(iso); return `${SHORT_DAYS[d.getDay()]} ${d.getDate()}/${d.getMonth() + 1}` }

function Logos({ dark = false, size = 'sm' }) {
  const galiaH = size === 'sm' ? 'h-[26px]' : 'h-10'
  const magnoliaH = size === 'sm' ? 'h-11' : 'h-[76px]'
  return (
    <div className="relative flex items-center justify-center gap-4">
      <img src={dark ? '/magnolia/galia-crema.png' : '/magnolia/galia-ciruela.png'} alt="Galia Café" className={`${galiaH} w-auto`} />
      <span className={`text-base ${dark ? 'text-mg-cream' : 'text-mg-plum'}`} aria-hidden="true">×</span>
      <img src={dark ? '/magnolia/magnolia-cocina-crema.png' : '/magnolia/magnolia-cocina.png'} alt="Magnolia Cocina"
        className={`${magnoliaH} w-auto -translate-y-[20%]`} />
    </div>
  )
}

// Hora en que termina la cena (el último turno entra a las 22, la noche sigue hasta la medianoche).
const DINNER_END = '00:00hs'

function TopBar() {
  return <header className="bg-mg-nightbar px-5 py-3.5"><Logos dark /></header>
}

const MAPS_URL = 'https://www.google.com/maps/search/?api=1&query=Galia+Caf%C3%A9%2C+Av.+Lorenzo+Casey+581%2C+Luj%C3%A1n'
const WHATSAPP_URL = 'https://wa.me/5492323344221'

function Footer({ event }) {
  return (
    <footer className="flex flex-col items-center gap-2.5 px-5 pb-12 pt-10 text-center">
      <img src="/magnolia/magnolia-rama-ciruela.png" alt="" aria-hidden="true" className="w-32" />
      <img src="/magnolia/galia-ciruela.png" alt="Galia Café" className="h-[30px] w-auto" />
      <span className="text-[11px] tracking-[3px]">UN LUGAR PARA TODOS</span>
      <a href={MAPS_URL} target="_blank" rel="noreferrer" className="text-xs font-light underline-offset-2 hover:underline">
        {event?.address || 'Galia Café Luján'}
      </a>
      <a href={WHATSAPP_URL} target="_blank" rel="noreferrer" className="text-[10px] font-light text-mg-muted underline-offset-2 hover:underline">
        ¿Dudas con tu reserva? Escribinos por WhatsApp.
      </a>
    </footer>
  )
}

function Shell({ event, children }) {
  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col bg-mg-cream">
      <TopBar />
      <main className="flex-1">{children}</main>
      <Footer event={event} />
    </div>
  )
}

function Pill({ children, tone = 'sand' }) {
  const tones = { sand: 'bg-mg-sand', lime: 'bg-mg-lime', plum: 'bg-mg-plum text-mg-cream' }
  return <span className={`rounded-full px-3 py-1.5 text-[11px] tracking-[0.4px] ${tones[tone]}`}>{children}</span>
}

function Dotted() {
  return <div className="border-t-2 border-dotted border-mg-terracotta" />
}

function Hero({ event, free }) {
  return (
    <section className="relative overflow-hidden bg-mg-night px-6 pb-14 pt-44 text-mg-cream">
      <img src="/magnolia/magnolia-rama-crema.png" alt="" aria-hidden="true" className="absolute -right-12 -top-4 w-[22rem] rotate-[4deg] opacity-90" />
      <img src="/magnolia/magnolia-rama-terracota.png" alt="" aria-hidden="true" className="absolute -bottom-6 -left-32 w-72 -scale-x-100 rotate-[10deg] opacity-80" />
      <div className="relative flex flex-col gap-5">
        <span className="self-start rounded-full border border-mg-mustard px-3.5 py-1.5 text-[11px] tracking-[1.5px] text-mg-mustard">
          CENA POP-UP · {longDate(event.event_date).toUpperCase()}
        </span>
        <h1 className="font-headline text-[60px] leading-none">Dos cocinas, una misma mesa</h1>
        <p className="text-[15px] font-light leading-[23px]">
          {event.description || 'Galia y Magnolia Cocina se juntan una noche. Un menú completo para disfrutar, con maridaje opcional.'}
        </p>
        <a href="#reservar" className="flex min-h-[52px] items-center justify-center rounded-full bg-mg-mustard text-base font-medium text-mg-night">Reservá tu lugar</a>
        <span className="text-center text-xs font-light">Cupos limitados · quedan {free} lugares</span>
      </div>
    </section>
  )
}

function Facts({ event }) {
  const labels = event.availability.slots.map((s) => s.label)
  return (
    <section className="grid grid-cols-3 gap-2 bg-mg-sand px-5 py-6">
      {[['CUÁNDO', shortDate(event.event_date)], ['HORARIO', `${labels[0]} a ${DINNER_END}`]].map(([k, v]) => (
        <div key={k} className="flex flex-col gap-0.5">
          <span className="text-[10px] tracking-[0.4px]">{k}</span>
          <span className="font-display text-xl">{v}</span>
        </div>
      ))}
      <div className="flex flex-col gap-0.5">
        <span className="text-[10px] tracking-[0.4px]">DÓNDE</span>
        <a href={MAPS_URL} target="_blank" rel="noreferrer" className="font-display text-xl underline-offset-2 hover:underline">Galia, Luján</a>
      </div>
    </section>
  )
}

function MenuSteps({ event }) {
  const hasOptions = (course) => event.options[course]?.length > 0
  const steps = [
    ...(hasOptions('cortesia') ? [['CORTESÍA', event.options.cortesia.map((o) => o.name).join(' · '), false]] : []),
    ['ENTRADA', null, true],
    ['PLATO PRINCIPAL', null, true],
    ['BEBIDA', event.drink_description || 'Incluida', false],
    ['POSTRE', hasOptions('postre') ? null : 'Se elige en la cena', hasOptions('postre')],
    ['CAFÉ', 'Para cerrar la noche', false],
  ]
  return (
    <section className="flex flex-col gap-4 px-5 pb-8 pt-10">
      <h2 className="font-display text-4xl leading-tight">El menú</h2>
      <p className="text-[13px] font-light leading-[19px] text-mg-muted">Cada comensal elige su entrada y su plato principal al reservar.</p>
      <ol className="border-t-2 border-dotted border-mg-terracotta">
        {steps.map(([title, detail, choice], index) => (
          <li key={title} className="flex gap-3.5 border-b-2 border-dotted border-mg-terracotta py-3.5">
            <span className="w-6 font-display text-[22px]">{index + 1}</span>
            <div className="flex flex-1 flex-col gap-1">
              <span className="text-sm tracking-[0.2px]">{title}
                {choice && <span className="ml-1.5 rounded-full bg-mg-plum px-2 py-0.5 text-[10px] text-mg-cream">A ELECCIÓN</span>}
              </span>
              {detail && <span className="text-xs font-light text-mg-muted">{detail}</span>}
            </div>
          </li>
        ))}
      </ol>
      <div className="flex gap-3.5 border-b-2 border-dotted border-mg-terracotta py-3.5">
        <span className="w-6 font-display text-[22px] text-mg-muted">+</span>
        <div className="flex flex-1 flex-col gap-1">
          <span className="text-sm tracking-[0.2px]">MARIDAJE</span>
          <span className="text-xs font-light text-mg-muted">+{money(event.pairing_price)} opcional por persona</span>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <Pill>AGUA LIBRE</Pill>
        {event.options.sin_tacc.length > 0 && <Pill>OPCIÓN SIN TACC</Pill>}
        {event.options.vegetariano.length > 0 && <Pill>OPCIÓN VEGETARIANA</Pill>}
      </div>
    </section>
  )
}

function Prices({ event }) {
  return (
    <section className="flex flex-col gap-3 px-5 pb-10">
      <div className="flex flex-col gap-3.5 rounded-3xl bg-white p-6">
        <div className="flex items-center justify-between gap-3">
          <div><p className="text-[17px] font-medium">MENÚ COMPLETO</p><p className="text-xs font-light text-mg-muted">Por persona, 5 pasos</p></div>
          <span className="rounded-full bg-mg-plum px-3.5 py-1.5 text-[15px] font-bold text-mg-cream">{money(event.menu_price)}</span>
        </div>
        <Dotted />
        <div className="flex items-center justify-between gap-3">
          <div><p className="text-[17px] font-medium">MARIDAJE</p><p className="text-xs font-light text-mg-muted">Opcional, por persona</p></div>
          <span className="rounded-full bg-mg-lime px-3.5 py-1.5 text-[15px] font-bold">+{money(event.pairing_price)}</span>
        </div>
        {event.kids_menu_price != null && (<>
          <Dotted />
          <div className="flex items-center justify-between gap-3">
            <div><p className="text-[17px] font-medium">MENÚ INFANTIL</p><p className="text-xs font-light text-mg-muted">Por niño, plato a elección</p></div>
            <span className="rounded-full bg-mg-plum px-3.5 py-1.5 text-[15px] font-bold text-mg-cream">{money(event.kids_menu_price)}</span>
          </div>
        </>)}
      </div>
      <p className="text-center text-xs font-light leading-[18px]">
        Para confirmar tu reserva se abona el {event.deposit_percent}% de seña con Mercado Pago. El resto, la noche de la cena.
      </p>
    </section>
  )
}

const fieldClass = 'h-12 rounded-[14px] border-[1.5px] border-mg-sand2 bg-white px-3.5 text-[15px] text-mg-plum focus:border-mg-plum focus:outline-none'

function Field({ label, error, ...props }) {
  return (
    <label className="flex flex-col gap-1.5 text-xs">{label}
      <input className={fieldClass} aria-invalid={Boolean(error)} {...props} />
      {error && <span className="text-xs font-medium text-red-700">{error}</span>}
    </label>
  )
}

function Choice({ options, value, onPick, label }) {
  return (
    <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={label}>
      {options.map((o) => {
        const on = o.id === value
        return (
          <button key={o.id} type="button" role="radio" aria-checked={on} onClick={() => onPick(o.id)}
            className={`min-h-[44px] rounded-full border-[1.5px] px-4 text-left text-[13px] ${on ? 'border-mg-plum bg-mg-plum text-mg-cream' : 'border-mg-sand2 bg-white'}`}>
            {o.name}{o.description && <span className="block text-[11px] font-light opacity-80">{o.description}</span>}
          </button>
        )
      })}
    </div>
  )
}

function Toggle({ label, hint, checked, onChange }) {
  return (
    <label className="flex min-h-[44px] items-center justify-between gap-3 text-sm">
      <span className="flex flex-col">{label}{hint && <span className="text-xs font-light text-mg-muted">{hint}</span>}</span>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="h-6 w-6 accent-mg-plum" />
    </label>
  )
}

function GuestCard({ index, guest, event, errors, onChange }) {
  const set = (key) => (value) => onChange({ ...guest, [key]: value })
  // Al pasar de adulto a niño (o al revés) los platos elegidos ya no valen: se vuelven a elegir.
  const setChild = (isChild) => onChange({ ...guest, is_child: isChild, starter_option_id: null, main_option_id: null, pairing: false })
  const kidsMenu = event.kids_menu_price != null
  return (
    <div className="flex flex-col gap-4 rounded-3xl bg-white p-5">
      <span className="font-display text-[22px]">Comensal {index + 1}</span>
      {kidsMenu && <Toggle label="Es menú infantil" hint={money(event.kids_menu_price)} checked={guest.is_child} onChange={setChild} />}
      {guest.is_child ? (<>
        {event.options.infantil_entrada.length > 0 && (
          <div className="flex flex-col gap-2">
            <span className="text-[11px] tracking-[0.4px]">ENTRADA</span>
            <Choice label={`Entrada del menú infantil del comensal ${index + 1}`} options={event.options.infantil_entrada} value={guest.starter_option_id} onPick={set('starter_option_id')} />
            {errors[`guests.${index}.starter`] && <span className="text-xs font-medium text-red-700">{errors[`guests.${index}.starter`]}</span>}
          </div>
        )}
        <div className="flex flex-col gap-2">
          <span className="text-[11px] tracking-[0.4px]">PLATO PRINCIPAL</span>
          <Choice label={`Plato principal del menú infantil del comensal ${index + 1}`} options={event.options.infantil} value={guest.main_option_id} onPick={set('main_option_id')} />
          {errors[`guests.${index}.main`] && <span className="text-xs font-medium text-red-700">{errors[`guests.${index}.main`]}</span>}
        </div>
        {event.options.infantil_postre.length > 0 && (
          <div className="flex flex-col gap-2">
            <span className="text-[11px] tracking-[0.4px]">POSTRE</span>
            <Choice label={`Postre del menú infantil del comensal ${index + 1}`} options={event.options.infantil_postre} value={guest.dessert_option_id} onPick={set('dessert_option_id')} />
            {errors[`guests.${index}.dessert`] && <span className="text-xs font-medium text-red-700">{errors[`guests.${index}.dessert`]}</span>}
          </div>
        )}
      </>
      ) : (<>
      <div className="flex flex-col gap-2">
        <span className="text-[11px] tracking-[0.4px]">ENTRADA</span>
        <Choice label={`Entrada del comensal ${index + 1}`} options={event.options.entrada} value={guest.starter_option_id} onPick={set('starter_option_id')} />
        {errors[`guests.${index}.starter`] && <span className="text-xs font-medium text-red-700">{errors[`guests.${index}.starter`]}</span>}
      </div>
      <div className="flex flex-col gap-2">
        <span className="text-[11px] tracking-[0.4px]">PLATO PRINCIPAL</span>
        <Choice label={`Principal del comensal ${index + 1}`} options={event.options.principal} value={guest.main_option_id} onPick={set('main_option_id')} />
        {errors[`guests.${index}.main`] && <span className="text-xs font-medium text-red-700">{errors[`guests.${index}.main`]}</span>}
      </div>
      </>)}
      <Dotted />
      {!guest.is_child && <Toggle label="Sumar maridaje" hint={`+${money(event.pairing_price)}`} checked={guest.pairing} onChange={set('pairing')} />}
      <Toggle label="Menú sin TACC" checked={guest.gluten_free} onChange={set('gluten_free')} />
      <Toggle label="Menú vegetariano" checked={guest.vegetarian} onChange={set('vegetarian')} />
      <label className="flex flex-col gap-1.5 text-sm">Alergias o restricciones
        <textarea rows={2} maxLength={255} value={guest.allergies} onChange={(e) => set('allergies')(e.target.value)}
          placeholder="Contanos si hay algo que no puede comer"
          className="resize-none rounded-[14px] border-[1.5px] border-mg-sand2 bg-mg-cream px-3.5 py-2.5 text-sm focus:border-mg-plum focus:outline-none" />
      </label>
    </div>
  )
}

function ReservationForm({ event, onConflict }) {
  const [form, setForm] = useState({ name: '', email: '', phone: '', slotId: null, guests: [emptyGuest()] })
  const [errors, setErrors] = useState({})
  const [sending, setSending] = useState(false)
  const [serverError, setServerError] = useState('')
  const requestId = useRef(null)
  const set = (key) => (value) => { setForm((f) => ({ ...f, [key]: value })); requestId.current = null }
  const free = form.slotId ? slotFree(event, form.slotId) : 0
  const maxGuests = Math.max(1, free || 15)
  const { total, deposit, pairings, adults, kids } = estimate(event, form.guests)

  const pickSlot = (slot) => {
    set('slotId')(slot.id)
    if (form.guests.length > slot.free) set('guests')(resizeGuests(form.guests, Math.max(1, slot.free)))
  }

  const submit = async () => {
    const found = validate(form, event)
    setErrors(found)
    setServerError('')
    if (Object.keys(found).length) return
    if (!requestId.current) requestId.current = newRequestId()
    setSending(true)
    try {
      const result = await dinnerApi.reserve(toPayload(form, requestId.current))
      if (!result?.init_point) throw new ApiError(502, { error: 'No pudimos generar el pago, probá de nuevo' })
      window.location.assign(result.init_point)
    } catch (error) {
      setSending(false)
      if (!keepRequestId(error)) requestId.current = null
      if (error instanceof ApiError && error.status === 409) onConflict(error.body?.availability)
      setServerError(error.message)
    }
  }

  return (
    <section id="reservar" className="flex flex-col gap-6 bg-mg-sand px-5 py-10">
      <div className="flex flex-col gap-1.5">
        <h2 className="font-display text-4xl leading-tight">Reservá tu lugar</h2>
        <p className="text-[13px] font-light">Te lleva un par de minutos.</p>
      </div>

      <div className="flex flex-col gap-3">
        <span className="text-[11px] font-medium tracking-[0.4px]">1 · TUS DATOS</span>
        <Field label="Nombre y apellido" value={form.name} onChange={(e) => set('name')(e.target.value)} error={errors.name} autoComplete="name" />
        <Field label="Mail" type="email" value={form.email} onChange={(e) => set('email')(e.target.value)} error={errors.email} autoComplete="email" inputMode="email" />
        <Field label="Teléfono" type="tel" value={form.phone} onChange={(e) => set('phone')(e.target.value)} error={errors.phone} autoComplete="tel" inputMode="tel" />
      </div>

      <div className="flex flex-col gap-3">
        <span className="text-[11px] font-medium tracking-[0.4px]">2 · HORARIO</span>
        <div className="grid grid-cols-2 gap-2.5" role="radiogroup" aria-label="Horario">
          {event.availability.slots.map((slot) => {
            const on = slot.id === form.slotId
            const full = slot.free === 0
            return (
              <button key={slot.id} type="button" role="radio" aria-checked={on} disabled={full} onClick={() => pickSlot(slot)}
                className={`flex min-h-16 flex-col items-center justify-center gap-0.5 rounded-2xl border-[1.5px] ${
                  full ? 'border-dashed border-mg-sand2 text-mg-muted' : on ? 'border-mg-plum bg-mg-plum text-mg-cream' : 'border-mg-sand2 bg-white'}`}>
                <span className={`font-display text-[22px] ${full ? 'line-through' : ''}`}>{slot.label}</span>
                <span className="text-[11px]">{full ? 'Completo' : `Quedan ${slot.free} lugares`}</span>
              </button>
            )
          })}
        </div>
        {errors.slot && <span className="text-xs font-medium text-red-700">{errors.slot}</span>}
      </div>

      <div className="flex flex-col gap-3">
        <span className="text-[11px] font-medium tracking-[0.4px]">3 · COMENSALES</span>
        <div className="flex items-center justify-between rounded-2xl bg-white py-2 pl-4 pr-2">
          <span className="text-sm">¿Cuántos son?</span>
          <div className="flex items-center gap-3.5">
            <button type="button" aria-label="Uno menos" disabled={form.guests.length <= 1}
              onClick={() => set('guests')(resizeGuests(form.guests, form.guests.length - 1))}
              className="h-11 w-11 rounded-full border-[1.5px] border-mg-plum bg-white text-xl disabled:opacity-40">−</button>
            <span className="min-w-4 text-center font-display text-[26px]" aria-live="polite">{form.guests.length}</span>
            <button type="button" aria-label="Uno más" disabled={form.guests.length >= maxGuests}
              onClick={() => set('guests')(resizeGuests(form.guests, form.guests.length + 1))}
              className="h-11 w-11 rounded-full border-[1.5px] border-mg-plum bg-mg-plum text-xl text-mg-cream disabled:opacity-40">+</button>
          </div>
        </div>
        {errors.guests_count && <span className="text-xs font-medium text-red-700">{errors.guests_count}</span>}
      </div>

      <div className="flex flex-col gap-3">
        <span className="text-[11px] font-medium tracking-[0.4px]">4 · QUÉ COME CADA UNO</span>
        {form.guests.map((guest, index) => (
          <GuestCard key={index} index={index} guest={guest} event={event} errors={errors}
            onChange={(next) => set('guests')(form.guests.map((g, i) => (i === index ? next : g)))} />
        ))}
      </div>

      <div className="-mx-5 -mb-10 mt-2 flex flex-col gap-3.5 bg-mg-night px-5 pb-10 pt-8 text-mg-cream">
        <span className="font-display text-[28px]">Tu reserva</span>
        <span className="text-[13px] font-light">
          {shortDate(event.event_date)}{form.slotId ? ` · ${event.availability.slots.find((s) => s.id === form.slotId)?.label}` : ''} · {form.guests.length} {form.guests.length === 1 ? 'comensal' : 'comensales'}
        </span>
        <Dotted />
        {adults > 0 && <div className="flex justify-between text-sm font-light"><span>{adults} {adults === 1 ? 'menú completo' : 'menús completos'}</span><span>{money(adults * event.menu_price)}</span></div>}
        {kids > 0 && <div className="flex justify-between text-sm font-light"><span>{kids} {kids === 1 ? 'menú infantil' : 'menús infantiles'}</span><span>{money(kids * event.kids_menu_price)}</span></div>}
        {pairings > 0 && <div className="flex justify-between text-sm font-light"><span>{pairings} {pairings === 1 ? 'maridaje' : 'maridajes'}</span><span>{money(pairings * event.pairing_price)}</span></div>}
        <div className="flex justify-between text-[15px] font-medium"><span>Total</span><span>{money(total)}</span></div>
        <Dotted />
        <div className="flex items-baseline justify-between"><span className="text-sm">Seña hoy ({event.deposit_percent}%)</span><span className="font-display text-[34px]">{money(deposit)}</span></div>
        <div className="flex justify-between text-[13px] font-light"><span>Saldo a pagar en la cena</span><span>{money(total - deposit)}</span></div>
        {serverError && <p className="rounded-xl bg-mg-cream px-3 py-2 text-sm font-medium text-mg-plum" role="alert">{serverError}</p>}
        <button type="button" disabled={sending} onClick={submit}
          className="mt-2 min-h-14 rounded-full bg-mg-mustard text-base font-medium text-mg-night disabled:opacity-60">
          {sending ? 'Te llevamos a Mercado Pago…' : 'Pagar seña con Mercado Pago'}
        </button>
        <p className="text-center text-xs font-light leading-[18px]">Te guardamos los lugares {event.hold_minutes} minutos mientras pagás.</p>
      </div>
    </section>
  )
}

// flowerSpace deja lugar arriba o abajo para que la rama de magnolia no quede debajo del texto.
function StateCard({ dark = false, badge, title, children, flower, flowerSpace }) {
  return (
    <section className={`relative mx-5 my-8 flex min-h-[520px] flex-col justify-center gap-5 overflow-hidden rounded-3xl px-7 py-8 ${{ top: 'pt-36', bottom: 'pb-40' }[flowerSpace] ?? ''} ${dark ? 'bg-mg-night text-mg-cream' : 'bg-mg-cream'}`}>
      {flower}
      <div className="relative flex flex-col gap-5">
        <div className="self-start"><Logos dark={dark} size="lg" /></div>
        {badge}
        <h2 className="font-headline text-[52px] leading-none">{title}</h2>
        {children}
      </div>
    </section>
  )
}

function Closed({ event }) {
  return (
    <StateCard dark flowerSpace="top" title="Dos cocinas, una misma mesa"
      badge={<span className="self-start rounded-full border border-mg-mustard px-3.5 py-1.5 text-[11px] tracking-[1.5px] text-mg-mustard">PRÓXIMAMENTE</span>}
      flower={<img src="/magnolia/magnolia-rama-crema.png" alt="" aria-hidden="true" className="absolute -right-10 -top-10 w-80 rotate-[6deg] opacity-80" />}>
      <p className="text-[15px] font-light leading-[23px]">Estamos terminando el menú con Magnolia Cocina. Muy pronto abrimos las reservas para el {longDate(event.event_date)}.</p>
      <p className="rounded-full border-[1.5px] border-mg-cream px-4 py-3 text-center text-[15px]">Seguinos en Instagram para enterarte</p>
    </StateCard>
  )
}

// La última cena ya pasó y todavía no hay otra fecha cargada en Galia.
function NoNextDate() {
  return (
    <StateCard dark flowerSpace="top" title="Dos cocinas, una misma mesa"
      badge={<span className="self-start rounded-full border border-mg-mustard px-3.5 py-1.5 text-[11px] tracking-[1.5px] text-mg-mustard">PRÓXIMAMENTE</span>}
      flower={<img src="/magnolia/magnolia-rama-crema.png" alt="" aria-hidden="true" className="absolute -right-10 -top-10 w-80 rotate-[6deg] opacity-80" />}>
      <p className="text-[15px] font-light leading-[23px]">Pronto anunciamos la próxima fecha.</p>
      <p className="rounded-full border-[1.5px] border-mg-cream px-4 py-3 text-center text-[15px]">Seguinos en Instagram para enterarte</p>
    </StateCard>
  )
}

function SoldOut({ event }) {
  return (
    <StateCard flowerSpace="bottom" title="¡Mesa completa!"
      badge={<span className="self-start rounded-full bg-mg-plum px-3.5 py-1.5 text-[11px] font-medium tracking-[1px] text-mg-cream">AGOTADO</span>}
      flower={<img src="/magnolia/magnolia-rama-ciruela.png" alt="" aria-hidden="true" className="absolute -bottom-6 -right-16 w-80 -rotate-[4deg] opacity-70" />}>
      <p className="text-[15px] font-light leading-[23px]">Se ocuparon los lugares de la cena con Magnolia Cocina del {longDate(event.event_date)}. Gracias por las ganas: avisamos en Instagram si se libera alguno.</p>
      <p className="rounded-2xl bg-mg-sand px-4 py-3.5 text-[13px] font-light">¿Ya reservaste? Tu código te llegó por mail.</p>
    </StateCard>
  )
}

function Confirmed({ reservation, event }) {
  return (
    <div className="flex flex-col">
      <section className="flex flex-col items-center gap-3.5 px-6 pb-8 pt-10 text-center">
        <Logos size="lg" />
        <h1 className="font-display text-[44px] leading-none">¡Reserva confirmada!</h1>
        <p className="text-sm font-light leading-[21px]">Gracias, {reservation.first_name}. Te mandamos el detalle por mail.</p>
        <div className="mt-2 flex flex-col items-center gap-1 rounded-3xl bg-white px-7 py-4">
          <span className="text-[10px] tracking-[0.4px]">CÓDIGO DE RESERVA</span>
          <span className="font-display text-[34px] tracking-[2px]">{reservation.code}</span>
        </div>
      </section>
      <section className="flex flex-col gap-3 px-5 pb-6">
        <div className="grid grid-cols-3 gap-2 rounded-3xl bg-mg-sand p-[18px]">
          {[['DÍA', shortDate(reservation.event_date)], ['HORARIO', reservation.slot], ['COMENSALES', reservation.guests_count]].map(([k, v]) => (
            <div key={k} className="flex flex-col gap-0.5"><span className="text-[10px] tracking-[0.4px]">{k}</span><span className="font-display text-xl">{v}</span></div>
          ))}
        </div>
        <div className="flex flex-col gap-3 rounded-3xl bg-white p-5">
          <span className="font-display text-[22px]">Lo que eligieron</span>
          {reservation.guests.map((g, i) => (
            <div key={g.position} className="flex flex-col gap-1">
              {i > 0 && <div className="mb-2"><Dotted /></div>}
              <span className="text-sm font-medium">COMENSAL {g.position}</span>
              <span className="text-[13px] font-light">{g.starter} · {g.main}</span>
              <div className="flex flex-wrap gap-1.5">
                {g.pairing && <span className="rounded-full bg-mg-lime px-2.5 py-0.5 text-[10px]">CON MARIDAJE</span>}
                {g.gluten_free && <span className="rounded-full bg-mg-sand px-2.5 py-0.5 text-[10px]">SIN TACC</span>}
                {g.vegetarian && <span className="rounded-full bg-mg-sand px-2.5 py-0.5 text-[10px]">VEGETARIANO</span>}
                {g.allergies && <span className="rounded-full bg-mg-sand px-2.5 py-0.5 text-[10px]">ALERGIA: {g.allergies.toUpperCase()}</span>}
              </div>
            </div>
          ))}
          <Dotted />
          <span className="text-xs font-light text-mg-muted">Incluye {(event?.includes ?? []).join(', ').toLowerCase()}.</span>
        </div>
        <div className="flex flex-col gap-2.5 rounded-3xl bg-mg-night p-5 text-mg-cream">
          <div className="flex justify-between text-sm font-light"><span>Total</span><span>{money(reservation.total)}</span></div>
          <div className="flex justify-between text-sm font-light"><span>Seña pagada</span><span>{money(reservation.deposit)}</span></div>
          <Dotted />
          <div className="flex items-baseline justify-between"><span className="text-sm">Saldo en la cena</span><span className="font-display text-3xl">{money(reservation.balance)}</span></div>
        </div>
        <a href={WHATSAPP_URL} target="_blank" rel="noreferrer" className="text-center text-xs font-light text-mg-muted underline-offset-2 hover:underline">Si necesitás cambiar algo, escribinos por WhatsApp con tu código.</a>
      </section>
    </div>
  )
}

function NoSeat({ reservation }) {
  return (
    <section className="mx-5 my-8 flex flex-col items-center gap-4 rounded-3xl bg-mg-cream px-7 py-8 text-center">
      <Logos size="lg" />
      <h2 className="font-display text-[40px] leading-tight">Recibimos tu pago, pero el horario se llenó</h2>
      <p className="text-sm font-light leading-[21px]">
        El pago llegó cuando ya no quedaban lugares en ese horario. Te vamos a escribir por <a href={WHATSAPP_URL} target="_blank" rel="noreferrer" className="underline underline-offset-2">WhatsApp</a> para ofrecerte otro horario o devolverte la seña.
      </p>
      <div className="flex flex-col items-center gap-1 rounded-3xl bg-white px-6 py-3.5">
        <span className="text-[10px] tracking-[0.4px]">CÓDIGO DE RESERVA</span>
        <span className="font-display text-[28px] tracking-[2px]">{reservation.code}</span>
      </div>
      <p className="text-xs font-light text-mg-muted">Guardá este código por si necesitás escribirnos.</p>
    </section>
  )
}

function Waiting({ reservation, gaveUp, onRestart }) {
  const expired = reservation?.status === 'vencida'
  return (
    <section className="mx-5 my-8 flex flex-col items-center gap-4 rounded-3xl bg-mg-cream px-7 py-8 text-center">
      <Logos size="lg" />
      <h2 className="font-display text-[40px] leading-tight">{expired ? 'El tiempo para pagar venció' : 'Estamos confirmando tu pago'}</h2>
      <p className="text-sm font-light leading-[21px]">
        {expired ? 'Tus lugares se liberaron. Podés volver a reservar si todavía hay lugar.'
          : gaveUp ? 'Mercado Pago todavía no nos avisó. Si pagaste, en un rato te llega el mail de confirmación.'
            : 'Mercado Pago nos está avisando. Esto tarda unos segundos, no cierres esta página.'}
      </p>
      {reservation && (
        <div className="flex flex-col items-center gap-1 rounded-3xl bg-white px-6 py-3.5">
          <span className="text-[10px] tracking-[0.4px]">CÓDIGO DE RESERVA</span>
          <span className="font-display text-[28px] tracking-[2px]">{reservation.code}</span>
        </div>
      )}
      <div className="w-full"><Dotted /></div>
      {!expired && <p className="text-xs font-light leading-[18px] text-mg-muted">Si el pago no se completó, tus lugares se liberan a los 15 minutos y podés volver a reservar.</p>}
      {!expired && reservation?.init_point && (
        <a href={reservation.init_point} className="flex min-h-12 w-full items-center justify-center rounded-full bg-mg-plum text-[15px] text-mg-cream">Volver a intentar el pago</a>
      )}
      {(expired || gaveUp) && (
        <button type="button" onClick={onRestart} className="min-h-12 w-full rounded-full border-[1.5px] border-mg-plum text-[15px]">Volver a reservar</button>
      )}
    </section>
  )
}

function useReservationReturn() {
  const code = useMemo(() => new URLSearchParams(window.location.search).get('reserva'), [])
  const [state, setState] = useState({ reservation: null, gaveUp: false, error: '' })
  useEffect(() => {
    if (!code) return undefined
    let tries = 0
    let timer
    let cancelled = false
    const check = async () => {
      try {
        const reservation = await dinnerApi.status(code)
        if (cancelled) return
        tries += 1
        const done = reservation.status !== 'pendiente'
        setState({ reservation, gaveUp: !done && tries >= POLL_TRIES, error: '' })
        if (!done && tries < POLL_TRIES) timer = setTimeout(check, POLL_MS)
      } catch (error) {
        if (!cancelled) setState((s) => ({ ...s, error: error.message }))
      }
    }
    check()
    return () => { cancelled = true; clearTimeout(timer) }
  }, [code])
  return { code, ...state }
}

export default function MagnoliaApp() {
  const [event, setEvent] = useState(null)
  const [loadError, setLoadError] = useState('')
  const back = useReservationReturn()

  const load = useCallback(() => {
    dinnerApi.event().then(setEvent).catch((error) => setLoadError(error.message))
  }, [])
  useEffect(load, [load])

  const restart = () => window.location.assign(window.location.pathname)
  const onConflict = (availability) => {
    if (availability) setEvent((e) => ({ ...e, availability }))
    else load()
  }

  if (back.code) {
    const screen = returnScreen(back.reservation)
    return (
      <Shell event={event}>
        {back.error && <p className="m-5 rounded-2xl bg-white p-4 text-sm" role="alert">{back.error}</p>}
        {!back.error && screen === 'confirmed' && <Confirmed reservation={back.reservation} event={event} />}
        {!back.error && screen === 'no_seat' && <NoSeat reservation={back.reservation} />}
        {!back.error && screen === 'waiting' && <Waiting reservation={back.reservation} gaveUp={back.gaveUp} onRestart={restart} />}
      </Shell>
    )
  }
  if (loadError) return <Shell><p className="m-5 rounded-2xl bg-white p-4 text-sm" role="alert">{loadError}</p></Shell>
  if (!event) return <Shell><p className="p-10 text-center text-sm text-mg-muted">Cargando…</p></Shell>
  if (event.upcoming === false) return <Shell event={event}><NoNextDate /></Shell>
  if (!event.reservations_open) return <Shell event={event}><Closed event={event} /></Shell>
  if (event.availability.total_free === 0) return <Shell event={event}><SoldOut event={event} /></Shell>
  return (
    <Shell event={event}>
      <Hero event={event} free={event.availability.total_free} />
      <Facts event={event} />
      <MenuSteps event={event} />
      <Prices event={event} />
      <ReservationForm event={event} onConflict={onConflict} />
    </Shell>
  )
}
