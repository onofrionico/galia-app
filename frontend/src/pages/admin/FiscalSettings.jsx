import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { posFiscalApi } from '@/pos/api/posApi'
import { posKeys } from '@/pos/hooks/keys'
import { errorMessage } from '@/pos/utils/errors'

const ENVS = [['homologacion', 'Homologación (pruebas)'], ['produccion', 'Producción']]
const CONDITIONS = [['monotributo', 'Monotributo (Factura C)'], ['responsable_inscripto', 'Responsable inscripto (Factura A/B)']]
const card = 'space-y-3 rounded-xl bg-white p-5 shadow-sm'
const input = 'mt-1 w-full rounded border px-3 py-2'

function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'application/pkcs10' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function formFrom(emitter) {
  return {
    alias: emitter.alias ?? '', cuit: emitter.cuit ?? '', business_name: emitter.business_name ?? '',
    address: emitter.address ?? '', gross_income: emitter.gross_income ?? '', activity_start: emitter.activity_start ?? '',
    iva_condition: emitter.iva_condition, point_of_sale: emitter.point_of_sale ?? '',
    cf_id_threshold: emitter.cf_id_threshold ?? '', default_iva_rate: String(Number(emitter.default_iva_rate)),
    annual_limit: emitter.annual_limit ?? '', limit_warning_pct: String(emitter.limit_warning_pct ?? 80),
  }
}

// Ajustes → Facturación (admin): razones sociales (emisor, punto de venta, certificado, entorno, límite anual),
// cuál es la predeterminada y a qué razón social va cada medio de pago.
export default function FiscalSettings() {
  const queryClient = useQueryClient()
  const { data: emitters, isLoading, isError } = useQuery({ queryKey: posKeys.fiscalEmitters, queryFn: posFiscalApi.emitters })
  const [selectedId, setSelectedId] = useState(null)
  const [message, setMessage] = useState(null)

  const act = async (fn, ok) => {
    setMessage(null)
    try {
      const result = await fn()
      queryClient.invalidateQueries({ queryKey: posKeys.fiscal })
      setMessage({ ok: true, text: typeof ok === 'function' ? ok(result) : ok })
      return result
    } catch (err) {
      setMessage({ ok: false, text: errorMessage(err) })
      return null
    }
  }

  if (isError) return <p className="p-6 text-red-700">No se pudo cargar la configuración.</p>
  if (isLoading) return <p className="p-6">Cargando…</p>
  const selected = emitters.find((e) => e.id === selectedId) ?? emitters.find((e) => e.is_default) ?? emitters[0]
  const add = () => act(() => posFiscalApi.createEmitter({ alias: `Razón social ${emitters.length + 1}` }), 'Razón social agregada')
    .then((created) => created && setSelectedId(created.id))

  return (
    <div className="max-w-3xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h1 className="text-3xl">Facturación ARCA</h1>
        <Link to="/fiscal/billing" className="text-sm underline">Ver lo facturado por razón social →</Link>
      </div>
      {settings.environment === 'homologacion' && (
        <p className="rounded-lg bg-amber-50 p-3 text-amber-900">Modo pruebas (homologación): las facturas no tienen validez fiscal.</p>
      )}
      {settings.missing.length > 0 && (
        <p className="rounded-lg bg-red-50 p-3 text-red-800">Falta: {settings.missing.join(', ')}</p>
      )}
      {message && <p className={`rounded-lg p-3 ${message.ok ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'}`}>{message.text}</p>}

      <section className={card}>
        <h2 className="text-lg font-semibold">Razones sociales</h2>
        <p className="text-sm text-gray-600">
          La predeterminada factura todo lo que no tenga otra razón social asignada en "Medios de pago". Podés cambiarla cuando quieras.
        </p>
        <div className="flex flex-wrap gap-2">
          {emitters.map((e) => (
            <button key={e.id} type="button" onClick={() => setSelectedId(e.id)}
              className={`rounded px-3 py-1.5 text-sm ${selected?.id === e.id ? 'bg-galia-plum text-galia-cream' : 'bg-gray-100'} ${e.is_active ? '' : 'opacity-60'}`}>
              {e.display_name}
              {e.is_default && ' ★'}
              {!e.is_active && ' (desactivada)'}
              {e.is_active && e.missing.length > 0 && ' ⚠'}
            </button>
          ))}
          <button type="button" className="rounded border border-dashed px-3 py-1.5 text-sm" onClick={add}>+ Agregar razón social</button>
        </div>
      </section>

      {selected
        ? <EmitterEditor key={selected.id} emitter={selected} act={act} onDeleted={() => setSelectedId(null)} />
        : <p className="text-gray-600">Todavía no hay razones sociales: agregá una para empezar a facturar.</p>}

      {emitters.length > 0 && <Routing emitters={emitters} act={act} />}
    </div>
  )
}

function EmitterEditor({ emitter, act, onDeleted }) {
  const [form, setForm] = useState(() => formFrom(emitter))
  const [certEnv, setCertEnv] = useState('homologacion')
  const [certificate, setCertificate] = useState('')
  useEffect(() => { setForm(formFrom(emitter)) }, [emitter])

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const save = () => act(() => posFiscalApi.saveEmitter(emitter.id, {
    ...form,
    point_of_sale: form.point_of_sale === '' ? undefined : Number(form.point_of_sale),
    cf_id_threshold: form.cf_id_threshold === '' ? null : form.cf_id_threshold,
    annual_limit: form.annual_limit === '' ? null : form.annual_limit,
    limit_warning_pct: Number(form.limit_warning_pct),
    cuit: form.cuit === '' ? undefined : form.cuit,
  }), 'Datos guardados')
  const creds = emitter.credentials[certEnv]
  const switchEnv = (env) => {
    if (env === emitter.environment) return
    if (env === 'produccion' && !window.confirm(`Las facturas de ${emitter.display_name} van a tener validez fiscal. ¿Pasar a producción?`)) return
    act(() => posFiscalApi.saveEmitter(emitter.id, { environment: env }), 'Entorno cambiado')
  }
  const remove = () => {
    if (!window.confirm(`¿Borrar ${emitter.display_name}?`)) return
    act(() => posFiscalApi.deleteEmitter(emitter.id), 'Razón social borrada').then((r) => r && onDeleted())
  }

  return (
    <>
      {emitter.environment === 'homologacion' && (
        <p className="rounded-lg bg-amber-50 p-3 text-amber-900">{emitter.display_name} está en modo pruebas (homologación): sus facturas no tienen validez fiscal.</p>
      )}
      {emitter.missing.length > 0 && (
        <p className="rounded-lg bg-red-50 p-3 text-red-800">A {emitter.display_name} le falta: {emitter.missing.join(', ')}</p>
      )}

      <section className={card}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-lg font-semibold">{emitter.display_name}{emitter.is_default ? ' · predeterminada' : ''}</h2>
          {!emitter.is_default && emitter.is_active && (
            <button type="button" className="rounded border px-3 py-1.5 text-sm"
              onClick={() => act(() => posFiscalApi.setDefaultEmitter(emitter.id), `${emitter.display_name} es la predeterminada`)}>
              Hacer predeterminada
            </button>
          )}
          {!emitter.is_default && (
            <button type="button" className="rounded border px-3 py-1.5 text-sm"
              onClick={() => act(() => posFiscalApi.saveEmitter(emitter.id, { is_active: !emitter.is_active }),
                emitter.is_active ? 'Desactivada: lo suyo pasa a la predeterminada' : 'Activada')}>
              {emitter.is_active ? 'Desactivar' : 'Activar'}
            </button>
          )}
          {!emitter.is_default && (
            <button type="button" className="rounded border px-3 py-1.5 text-sm text-red-700" onClick={remove}>Borrar</button>
          )}
        </div>
        <h3 className="font-semibold">1. Emisor y punto de venta</h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="text-sm">Nombre corto (para reconocerla)<input className={input} value={form.alias} onChange={set('alias')} /></label>
          <label className="text-sm">CUIT<input className={input} value={form.cuit} onChange={set('cuit')} /></label>
          <label className="text-sm">Razón social<input className={input} value={form.business_name} onChange={set('business_name')} /></label>
          <label className="text-sm">Domicilio comercial<input className={input} value={form.address} onChange={set('address')} /></label>
          <label className="text-sm">Ingresos brutos<input className={input} value={form.gross_income} onChange={set('gross_income')} /></label>
          <label className="text-sm">Inicio de actividades<input type="date" className={input} value={form.activity_start} onChange={set('activity_start')} /></label>
          <label className="text-sm">Condición frente al IVA
            <select className={input} value={form.iva_condition} onChange={set('iva_condition')}>
              {CONDITIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
          <label className="text-sm">Punto de venta (RECE – web services)
            <input type="number" min="1" className={input} value={form.point_of_sale} onChange={set('point_of_sale')} />
          </label>
          <label className="text-sm">Identificar al consumidor final desde $
            <input type="number" min="0" className={input} value={form.cf_id_threshold} onChange={set('cf_id_threshold')} />
          </label>
          <label className="text-sm">Alícuota de IVA (solo A/B)
            <select className={input} value={form.default_iva_rate} onChange={set('default_iva_rate')}>
              {['0', '10.5', '21', '27'].map((r) => <option key={r} value={r}>{r.replace('.', ',')}%</option>)}
            </select>
          </label>
        </div>
        <p className="text-xs text-gray-500">El punto de venta se da de alta en ARCA como "RECE para aplicativo y web services".</p>

        <h3 className="pt-2 font-semibold">Tope de facturación (recategorización del monotributo)</h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="text-sm">Tope de 12 meses $ (vacío: sin tope)
            <input type="number" min="0" className={input} value={form.annual_limit} onChange={set('annual_limit')}
              placeholder="Ej.: tope de tu categoría de monotributo" />
          </label>
          <label className="text-sm">Avisarme al llegar al (%)
            <input type="number" min="1" max="100" className={input} value={form.limit_warning_pct} onChange={set('limit_warning_pct')} />
          </label>
        </div>
        <p className="text-xs text-gray-500">
          Se controla en cada corte de recategorización: en junio se miran los 12 meses de julio a junio y en diciembre, de enero a diciembre.
          En "Facturación por razón social" ves cuánto llevás hacia el próximo corte, cuánto podés facturar por mes para no pasarte y la proyección.
          Los administradores reciben una notificación al llegar al aviso y al pasarse (solo en producción).
        </p>
        <button type="button" className="rounded bg-galia-plum px-4 py-2 text-galia-cream" onClick={save}>Guardar</button>
      </section>

      <section className={card}>
        <h2 className="text-lg font-semibold">2. Certificado de {emitter.display_name}</h2>
        <div className="flex gap-2">
          {ENVS.map(([env, label]) => (
            <button key={env} type="button" onClick={() => setCertEnv(env)}
              className={`rounded px-3 py-1.5 text-sm ${certEnv === env ? 'bg-galia-plum text-galia-cream' : 'bg-gray-100'}`}>{label}</button>
          ))}
        </div>
        <p className="text-sm text-gray-700">
          {creds.has_certificate
            ? `Certificado cargado. Vence el ${new Date(creds.expires_at).toLocaleDateString('es-AR')}.`
            : 'Sin certificado.'}
          {creds.expires_soon && <span className="ml-2 font-semibold text-red-700">Vence pronto: generá uno nuevo.</span>}
        </p>
        <ol className="list-decimal space-y-2 pl-5 text-sm">
          <li>
            <button type="button" className="underline"
              onClick={() => {
                if (creds.has_certificate && !window.confirm('Generar un pedido nuevo reemplaza la clave y deja sin efecto el certificado actual de este entorno. ¿Seguir?')) return
                act(() => posFiscalApi.emitterCsr(emitter.id, certEnv), 'Pedido generado y descargado')
                  .then((csr) => csr && download(`galia-${emitter.cuit ?? emitter.id}-${certEnv}.csr`, csr))
              }}>
              Generar pedido de certificado (CSR)
            </button>{' '}
            y subilo en ARCA con la clave fiscal de esta razón social: {certEnv === 'homologacion' ? 'WSASS (homologación)' : '"Administración de certificados digitales"'}, asociándolo al servicio de facturación electrónica (wsfe).
          </li>
          <li>
            Pegá el certificado que te da ARCA:
            <textarea rows={6} className={`${input} font-mono text-xs`} value={certificate} onChange={(e) => setCertificate(e.target.value)}
              placeholder="-----BEGIN CERTIFICATE-----" />
            <button type="button" className="mt-2 rounded bg-galia-plum px-4 py-2 text-galia-cream"
              onClick={() => act(() => posFiscalApi.emitterCertificate(emitter.id, certEnv, certificate), 'Certificado guardado').then((r) => r && setCertificate(''))}>
              Guardar certificado
            </button>
          </li>
        </ol>
      </section>

      <section className={card}>
        <h2 className="text-lg font-semibold">3. Entorno y prueba</h2>
        <div className="flex flex-wrap gap-2">
          {ENVS.map(([env, label]) => (
            <button key={env} type="button" onClick={() => switchEnv(env)}
              className={`rounded px-3 py-1.5 text-sm ${emitter.environment === env ? 'bg-galia-plum text-galia-cream' : 'bg-gray-100'}`}>{label}</button>
          ))}
          <button type="button" className="ml-auto rounded border px-3 py-1.5 text-sm"
            onClick={() => act(() => posFiscalApi.emitterTest(emitter.id), (r) => `Conectado. ${r.label}`)}>Probar conexión</button>
        </div>
      </section>
    </>
  )
}

// A qué razón social va lo cobrado con cada medio de pago.
function Routing({ emitters, act }) {
  const { data, isLoading } = useQuery({ queryKey: posKeys.fiscalRouting, queryFn: posFiscalApi.routing })
  const [draft, setDraft] = useState({})
  useEffect(() => {
    if (data) setDraft(Object.fromEntries(data.methods.map((m) => [m.id, m.emitter_id ?? ''])))
  }, [data])
  if (isLoading || !data) return null
  const fallback = emitters.find((e) => e.is_default)
  const changed = data.methods.filter((m) => String(m.emitter_id ?? '') !== String(draft[m.id] ?? ''))
  const save = () => act(() => posFiscalApi.saveRouting(
    Object.fromEntries(changed.map((m) => [m.id, draft[m.id] === '' ? null : Number(draft[m.id])])),
  ), 'Medios de pago guardados')

  return (
    <section className={card}>
      <h2 className="text-lg font-semibold">Medios de pago → razón social</h2>
      <p className="text-sm text-gray-600">
        Lo cobrado con cada medio se factura con la razón social elegida. Si una venta tiene pagos que van a distintas razones sociales, se emite una factura por cada una.
      </p>
      <table className="w-full text-sm">
        <tbody className="divide-y">
          {data.methods.map((m) => (
            <tr key={m.id} className={m.is_active ? '' : 'opacity-60'}>
              <td className="py-2 pr-2">{m.name}{!m.is_active && ' (inactivo)'}</td>
              <td className="py-2">
                {m.invoiced_externally ? (
                  <span className="text-gray-500">Lo factura otro sistema (se cambia en Ajustes del POS)</span>
                ) : (
                  <select className="w-full rounded border px-2 py-1.5" value={draft[m.id] ?? ''}
                    onChange={(e) => setDraft({ ...draft, [m.id]: e.target.value })}>
                    <option value="">Predeterminada{fallback ? ` (${fallback.display_name})` : ''}</option>
                    {emitters.map((e) => (
                      <option key={e.id} value={e.id} disabled={!e.is_active}>{e.display_name}{e.is_active ? '' : ' (desactivada)'}</option>
                    ))}
                  </select>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <button type="button" disabled={changed.length === 0} className="rounded bg-galia-plum px-4 py-2 text-galia-cream disabled:opacity-50" onClick={save}>
        Guardar medios de pago
      </button>
    </section>
  )
}
