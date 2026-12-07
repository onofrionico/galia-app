import { useEffect, useState } from 'react'
import dinnerService from '../../services/dinnerService'
import { ErrorText, button, input } from '../loyalty/shared'
import { useDinnerMutation } from './dinnerUtils'

const COURSES = [
  ['cortesia', 'Cortesía'],
  ['entrada', 'Entradas'],
  ['principal', 'Platos principales'],
  ['infantil_entrada', 'Menú infantil · Entradas'],
  ['infantil', 'Menú infantil · Platos principales'],
  ['infantil_postre', 'Menú infantil · Postres'],
  ['vegetariano', 'Menú vegetariano'],
  ['sin_tacc_entrada', 'Menú sin TACC · Entradas'],
  ['sin_tacc', 'Menú sin TACC · Platos principales'],
  ['sin_tacc_postre', 'Menú sin TACC · Postres'],
  ['postre', 'Postres'],
]

function OptionRow({ option }) {
  const [name, setName] = useState(option.name)
  const [description, setDescription] = useState(option.description ?? '')
  const save = useDinnerMutation((body) => dinnerService.updateOption(option.id, body))
  const remove = useDinnerMutation(() => dinnerService.deleteOption(option.id))
  const dirty = name !== option.name || description !== (option.description ?? '')
  return (
    <li className={`space-y-2 py-3 ${option.is_active ? '' : 'opacity-60'}`}>
      <div className="flex flex-wrap gap-2">
        <input className={`${input} flex-1`} value={name} onChange={(e) => setName(e.target.value)} aria-label="Nombre" />
        <input className={`${input} flex-[2]`} value={description} placeholder="Descripción" onChange={(e) => setDescription(e.target.value)} aria-label="Descripción" />
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={button(true)} disabled={!dirty || save.isPending} onClick={() => save.mutate({ name, description })}>Guardar</button>
        <button type="button" className={button()} disabled={save.isPending} onClick={() => save.mutate({ is_active: !option.is_active })}>
          {option.is_active ? 'Desactivar' : 'Activar'}
        </button>
        <button type="button" className={button()} disabled={remove.isPending} onClick={() => remove.mutate()}>Borrar</button>
      </div>
      <ErrorText>{save.errorText || remove.errorText}</ErrorText>
    </li>
  )
}

function NewOption({ course, event }) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const create = useDinnerMutation(() => dinnerService.createOption(event.slug, { course, name, description }))
  return (
    <div className="space-y-2 pt-3">
      <div className="flex flex-wrap gap-2">
        <input className={`${input} flex-1`} value={name} placeholder="Nombre del plato" onChange={(e) => setName(e.target.value)} aria-label="Nombre del plato nuevo" />
        <input className={`${input} flex-[2]`} value={description} placeholder="Descripción" onChange={(e) => setDescription(e.target.value)} aria-label="Descripción del plato nuevo" />
        <button type="button" className={button(true)} disabled={!name.trim() || create.isPending}
          onClick={() => create.mutate(undefined, { onSuccess: () => { setName(''); setDescription('') } })}>Agregar</button>
      </div>
      <ErrorText>{create.errorText}</ErrorText>
    </div>
  )
}

// Sin precio no se ofrece menú infantil en la landing, aunque haya platos cargados.
function KidsMenuPrice({ event }) {
  const [price, setPrice] = useState('')
  useEffect(() => { setPrice(event.kids_menu_price ?? '') }, [event.kids_menu_price])
  const save = useDinnerMutation(() => dinnerService.updateEvent(event.slug, { kids_menu_price: price === '' ? null : Number(price) }))
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-end gap-2">
        <label className="block text-sm">Precio del menú infantil
          <input type="number" min="1" step="1" className={`${input} mt-1 block w-40`} value={price} placeholder="Sin menú infantil"
            onChange={(e) => setPrice(e.target.value)} />
        </label>
        <button type="button" className={button(true)} disabled={save.isPending || String(price) === String(event.kids_menu_price ?? '')}
          onClick={() => save.mutate()}>Guardar precio</button>
      </div>
      <p className="text-xs text-gray-500">Vacío: la landing no ofrece menú infantil. También hace falta al menos un plato activo.</p>
      <ErrorText>{save.errorText}</ErrorText>
    </div>
  )
}

function EventTexts({ event }) {
  const [fields, setFields] = useState({ event_date: '', description: '', drink_description: '', address: '' })
  useEffect(() => {
    setFields({ event_date: event.event_date ?? '', description: event.description ?? '', drink_description: event.drink_description ?? '', address: event.address ?? '' })
  }, [event.event_date, event.description, event.drink_description, event.address])
  const save = useDinnerMutation(() => dinnerService.updateEvent(event.slug, fields))
  const set = (key) => (e) => setFields({ ...fields, [key]: e.target.value })
  return (
    <div className="space-y-2 rounded-lg border p-3">
      <h3 className="font-semibold">Datos de la landing y el mail</h3>
      <label className="block text-sm">Fecha de la cena
        <input type="date" required className={`${input} mt-1 block w-48`} value={fields.event_date} onChange={set('event_date')} />
      </label>
      <label className="block text-sm">Bebida incluida
        <input className={`${input} mt-1 w-full`} value={fields.drink_description} onChange={set('drink_description')} placeholder="Ej.: una copa de vino o una gaseosa" />
      </label>
      <label className="block text-sm">Dirección
        <input className={`${input} mt-1 w-full`} value={fields.address} onChange={set('address')} />
      </label>
      <label className="block text-sm">Presentación
        <textarea className={`${input} mt-1 w-full py-2`} rows={3} value={fields.description} onChange={set('description')} />
      </label>
      <button type="button" className={button(true)} disabled={save.isPending || !fields.event_date} onClick={() => save.mutate()}>Guardar datos</button>
      <ErrorText>{save.errorText}</ErrorText>
    </div>
  )
}

export default function MenuTab({ event }) {
  return (
    <div className="space-y-4">
      {COURSES.map(([course, title]) => (
        <div key={course} className="rounded-lg border p-3">
          <h3 className="font-semibold">{title}</h3>
          <ul className="divide-y">
            {event.options.filter((o) => o.course === course).map((option) => <OptionRow key={option.id} option={option} />)}
          </ul>
          <NewOption course={course} event={event} />
          {course === 'sin_tacc_entrada' && (
            <p className="mt-1 text-xs text-gray-500">Al marcar "Menú sin TACC" en la reserva, el comensal elige entre estas opciones. Si un paso no tiene opciones sin TACC, se usan las comunes (y sin postre a elegir).</p>
          )}
          {course === 'postre' && (
            <p className="mt-1 text-xs text-gray-500">Si hay postres cargados, cada comensal elige el suyo al reservar. Si no, se elige en la cena.</p>
          )}
          {course === 'infantil' && <div className="mt-3 border-t pt-3"><KidsMenuPrice event={event} /></div>}
        </div>
      ))}
      <EventTexts event={event} />
    </div>
  )
}
