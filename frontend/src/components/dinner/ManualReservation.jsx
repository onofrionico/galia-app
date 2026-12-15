import { useState } from 'react'
import dinnerService from '../../services/dinnerService'
import { formatMoney } from '../../pos/utils/money'
import { ErrorText, button, input } from '../loyalty/shared'
import { activeOptions, emptyGuest, estimateDeposit, estimateTotal, guestCourses, resizeGuests, toManualPayload, useDinnerMutation, whatsappUrl } from './dinnerUtils'

const STEPS = [['starter', 'Entrada', 'starter_option_id'], ['main', 'Principal', 'main_option_id'], ['dessert', 'Postre', 'dessert_option_id']]
const HOLD_HOURS = [6, 12, 24, 48, 72]

function initialState() {
  return { name: '', phone: '', email: '', notes: '', slotId: '', depositMode: 'link', holdHours: 24, guests: [emptyGuest()] }
}

function GuestRow({ index, guest, options, kidsMenu, onChange }) {
  const set = (key) => (value) => onChange({ ...guest, [key]: value })
  // Al cambiar de menú (infantil o sin TACC) los platos elegidos ya no valen: se vuelven a elegir.
  const reset = { starter_option_id: '', main_option_id: '', dessert_option_id: '' }
  const courses = guestCourses(options, guest)
  return (
    <fieldset className="space-y-2 rounded border p-2">
      <legend className="px-1 text-sm font-medium">Comensal {index + 1}</legend>
      <div className="flex flex-wrap gap-3 text-sm">
        {kidsMenu && <label className="flex items-center gap-1"><input type="checkbox" checked={guest.is_child} onChange={(e) => onChange({ ...guest, ...reset, is_child: e.target.checked, pairing: false })} /> Menú infantil</label>}
        <label className="flex items-center gap-1"><input type="checkbox" checked={guest.gluten_free} onChange={(e) => onChange({ ...guest, ...(guest.is_child ? {} : reset), gluten_free: e.target.checked })} /> Sin TACC</label>
        <label className="flex items-center gap-1"><input type="checkbox" checked={guest.vegetarian} onChange={(e) => set('vegetarian')(e.target.checked)} /> Vegetariano</label>
        {!guest.is_child && <label className="flex items-center gap-1"><input type="checkbox" checked={guest.pairing} onChange={(e) => set('pairing')(e.target.checked)} /> Maridaje</label>}
      </div>
      <div className="flex flex-wrap gap-2">
        {STEPS.map(([step, label, field]) => courses[step] && (
          <select key={step} className={input} value={guest[field]} onChange={(e) => set(field)(e.target.value)} aria-label={`${label} del comensal ${index + 1}`}>
            <option value="">{label}…</option>
            {(options[courses[step]] ?? []).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        ))}
      </div>
      <input className={`${input} w-full`} maxLength={255} placeholder="Alergias o restricciones" value={guest.allergies} onChange={(e) => set('allergies')(e.target.value)} aria-label={`Alergias del comensal ${index + 1}`} />
    </fieldset>
  )
}

// Lo que queda después de cargar: el link de pago para mandar por WhatsApp, o la confirmación sin seña.
function Created({ reservation, onClose }) {
  const [copied, setCopied] = useState(false)
  const link = reservation.init_point
  const text = link
    ? `¡Hola, ${reservation.name.split(' ')[0]}! Para confirmar tu reserva ${reservation.code} para la cena Magnolia (${reservation.slot}, ${reservation.guests_count} comensales) pagá la seña de ${formatMoney(reservation.deposit)} acá: ${link}`
    : `¡Hola, ${reservation.name.split(' ')[0]}! Tu reserva ${reservation.code} para la cena Magnolia (${reservation.slot}, ${reservation.guests_count} comensales) está confirmada. El total de ${formatMoney(reservation.total)} se paga en la cena.`
  const wa = whatsappUrl(reservation.phone, text)
  const copy = () => navigator.clipboard?.writeText(link ?? text).then(() => setCopied(true))
  return (
    <div className="space-y-2 rounded border border-green-300 bg-green-50 p-3 text-sm">
      <p><strong>Reserva {reservation.code} cargada</strong> · {reservation.slot} · {reservation.guests_count} comensales · Total {formatMoney(reservation.total)}</p>
      {link
        ? <p>Queda pendiente hasta que pague la seña de {formatMoney(reservation.deposit)}. Mandale el link: se confirma sola al acreditarse.</p>
        : <p>Quedó confirmada sin seña: el total se cobra en la cena.{reservation.email && ' Le mandamos el mail de confirmación.'}</p>}
      {link && <p className="break-all font-mono text-xs">{link}</p>}
      <div className="flex flex-wrap gap-2">
        {wa && <a className={button(true)} href={wa} target="_blank" rel="noreferrer">Mandar por WhatsApp</a>}
        <button type="button" className={button()} onClick={copy}>{copied ? 'Copiado' : link ? 'Copiar link' : 'Copiar mensaje'}</button>
        <button type="button" className={button()} onClick={onClose}>Listo</button>
      </div>
    </div>
  )
}

export default function ManualReservation({ event, onClose }) {
  const [state, setState] = useState(initialState)
  const [created, setCreated] = useState(null)
  const options = activeOptions(event)
  const kidsMenu = event.kids_menu_price != null && (options.infantil?.length ?? 0) > 0
  const create = useDinnerMutation(() => dinnerService.createReservation(event.slug, toManualPayload(state, options)))
  if (created) return <Created reservation={created} onClose={onClose} />

  const set = (key) => (value) => setState((s) => ({ ...s, [key]: value }))
  const slot = event.summary.by_slot.find((s) => String(s.id) === String(state.slotId))
  const total = estimateTotal(event, state.guests)
  const deposit = estimateDeposit(event, total)
  const missing = !state.name.trim() || !state.phone.trim() || !state.slotId
    || state.guests.some((g) => {
      const courses = guestCourses(options, g)
      return STEPS.some(([step, , field]) => courses[step] && !g[field])
    })
  return (
    <form className="space-y-3 rounded border p-3" onSubmit={(e) => { e.preventDefault(); create.mutate(undefined, { onSuccess: setCreated }) }}>
      <h3 className="font-semibold">Nueva reserva (WhatsApp, teléfono o en persona)</h3>
      <div className="grid gap-2 sm:grid-cols-3">
        <input className={input} placeholder="Nombre" value={state.name} onChange={(e) => set('name')(e.target.value)} aria-label="Nombre" />
        <input className={input} placeholder="Teléfono" value={state.phone} onChange={(e) => set('phone')(e.target.value)} aria-label="Teléfono" />
        <input className={input} type="email" placeholder="Mail (opcional)" value={state.email} onChange={(e) => set('email')(e.target.value)} aria-label="Mail" />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <select className={input} value={state.slotId} onChange={(e) => set('slotId')(e.target.value)} aria-label="Horario">
          <option value="">Horario…</option>
          {event.summary.by_slot.map((s) => (
            <option key={s.id} value={s.id} disabled={s.free === 0}>{s.label} · {s.free} {s.free === 1 ? 'lugar libre' : 'lugares libres'}</option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm">Comensales
          <input type="number" min={1} max={Math.max(slot?.free ?? 20, 1)} className={`${input} w-20`} value={state.guests.length}
            onChange={(e) => set('guests')(resizeGuests(state.guests, Math.max(1, Number(e.target.value) || 1)))} />
        </label>
      </div>
      {state.guests.map((guest, index) => (
        <GuestRow key={index} index={index} guest={guest} options={options} kidsMenu={kidsMenu}
          onChange={(g) => set('guests')(state.guests.map((old, i) => (i === index ? g : old)))} />
      ))}
      <fieldset className="space-y-1 text-sm">
        <legend className="mb-1 font-medium">Seña</legend>
        <label className="flex items-center gap-1"><input type="radio" name="deposit-mode" checked={state.depositMode === 'link'} onChange={() => set('depositMode')('link')} /> Mandar link de pago de Mercado Pago (seña {formatMoney(deposit)})</label>
        {state.depositMode === 'link' && (
          <label className="ml-5 flex items-center gap-2">Lugares apartados por
            <select className={input} value={state.holdHours} onChange={(e) => set('holdHours')(Number(e.target.value))}>
              {HOLD_HOURS.map((h) => <option key={h} value={h}>{h} horas</option>)}
            </select>
          </label>
        )}
        <label className="flex items-center gap-1"><input type="radio" name="deposit-mode" checked={state.depositMode === 'none'} onChange={() => set('depositMode')('none')} /> Sin seña: queda confirmada y paga todo en la cena</label>
      </fieldset>
      <input className={`${input} w-full`} maxLength={255} placeholder="Nota interna (opcional, no la ve el cliente)" value={state.notes} onChange={(e) => set('notes')(e.target.value)} aria-label="Nota interna" />
      <p className="text-sm">Total estimado {formatMoney(total)}{state.depositMode === 'link' && ` · Seña ${formatMoney(deposit)}`}</p>
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={button(true)} disabled={missing || create.isPending}>Cargar reserva</button>
        <button type="button" className={button()} onClick={onClose}>Cancelar</button>
      </div>
      <ErrorText>{create.errorText}</ErrorText>
    </form>
  )
}
