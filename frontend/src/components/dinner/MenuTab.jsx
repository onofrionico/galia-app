import { useEffect, useState } from 'react'
import dinnerService from '../../services/dinnerService'
import { ErrorText, button, input } from '../loyalty/shared'
import { useDinnerMutation } from './dinnerUtils'

const COURSES = [['entrada', 'Entradas'], ['principal', 'Platos principales']]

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

function NewOption({ course }) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const create = useDinnerMutation(() => dinnerService.createOption({ course, name, description }))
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

function EventTexts({ event }) {
  const [fields, setFields] = useState({ description: '', drink_description: '', address: '' })
  useEffect(() => {
    setFields({ description: event.description ?? '', drink_description: event.drink_description ?? '', address: event.address ?? '' })
  }, [event.description, event.drink_description, event.address])
  const save = useDinnerMutation(() => dinnerService.updateEvent(fields))
  const set = (key) => (e) => setFields({ ...fields, [key]: e.target.value })
  return (
    <div className="space-y-2 rounded-lg border p-3">
      <h3 className="font-semibold">Textos de la landing y el mail</h3>
      <label className="block text-sm">Bebida incluida
        <input className={`${input} mt-1 w-full`} value={fields.drink_description} onChange={set('drink_description')} placeholder="Ej.: una copa de vino o una gaseosa" />
      </label>
      <label className="block text-sm">Dirección
        <input className={`${input} mt-1 w-full`} value={fields.address} onChange={set('address')} />
      </label>
      <label className="block text-sm">Presentación
        <textarea className={`${input} mt-1 w-full py-2`} rows={3} value={fields.description} onChange={set('description')} />
      </label>
      <button type="button" className={button(true)} disabled={save.isPending} onClick={() => save.mutate()}>Guardar textos</button>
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
          <NewOption course={course} />
        </div>
      ))}
      <EventTexts event={event} />
    </div>
  )
}
