import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { pedidosyaApi, posApi, posConfigApi } from '@/pos/api/posApi'
import { errorMessage } from '@/pos/utils/errors'

const card = 'space-y-3 rounded-xl bg-white p-5 shadow-sm'
const input = 'mt-1 w-full rounded border px-3 py-2'
const primary = 'rounded bg-galia-plum px-4 py-2 text-galia-cream disabled:opacity-50'
const secondary = 'rounded border px-3 py-1.5 text-sm disabled:opacity-50'
const keys = { settings: ['pedidosya', 'settings'], maps: ['pedidosya', 'maps'], events: ['pedidosya', 'events'] }

// Ajustes → PedidosYa (admin): clave PGP, credencial, datos del local, medios de pago y mapeo de productos.
export default function PedidosYaSettings() {
  const queryClient = useQueryClient()
  const { data: settings, isLoading, isError } = useQuery({ queryKey: keys.settings, queryFn: pedidosyaApi.settings })
  const { data: methods = [] } = useQuery({
    queryKey: ['pos-settings', 'payment-methods'], queryFn: () => posConfigApi.listResource('payment-methods'),
  })
  const { data: maps = [] } = useQuery({ queryKey: keys.maps, queryFn: pedidosyaApi.productMaps })
  const { data: events = [] } = useQuery({ queryKey: keys.events, queryFn: pedidosyaApi.events })
  const { data: catalog } = useQuery({ queryKey: ['pos', 'catalog'], queryFn: posApi.getCatalog })
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)
  const [encrypted, setEncrypted] = useState('')
  const [decrypted, setDecrypted] = useState(null)
  const [form, setForm] = useState({})
  const [newMap, setNewMap] = useState({ pedidosya_code: '', pedidosya_name: '', product_variant_id: '' })

  const act = async (fn, ok) => {
    setMessage(null)
    setBusy(true)
    try {
      const result = await fn()
      queryClient.invalidateQueries({ queryKey: ['pedidosya'] })
      setMessage({ ok: true, text: typeof ok === 'function' ? ok(result) : ok })
      return result
    } catch (err) {
      setMessage({ ok: false, text: errorMessage(err) })
      return null
    } finally {
      setBusy(false)
    }
  }

  if (isError) return <p className="p-6 text-red-700">No se pudo cargar la configuración.</p>
  if (isLoading) return <p className="p-6">Cargando…</p>

  const backend = (import.meta.env.VITE_API_URL || window.location.origin).replace(/\/$/, '')
  const pluginUrl = `${backend}/api/v1/pedidosya/plugin`
  const variants = (catalog?.products ?? []).flatMap((p) => p.variants.map((v) => ({
    id: v.id, label: p.variants.length > 1 ? `${p.name} · ${v.name}` : p.name,
  })))
  const field = (name) => form[name] ?? ''
  const setField = (name) => (e) => setForm({ ...form, [name]: e.target.value })

  const generateKey = () => {
    const replace = Boolean(settings.pgp_public_key)
    if (replace && !window.confirm('Si generás otra clave, la anterior deja de servir para descifrar lo que mande PedidosYa. ¿Seguir?')) return
    act(() => pedidosyaApi.generateKey(replace), 'Clave generada. Copiá la clave pública y pegala en el formulario de PedidosYa.')
  }

  const copyKey = async () => {
    try {
      await navigator.clipboard.writeText(settings.pgp_public_key)
      setMessage({ ok: true, text: 'Clave pública copiada' })
    } catch {
      setMessage({ ok: false, text: 'No se pudo copiar: seleccioná el texto y copialo a mano' })
    }
  }

  const decrypt = () => act(() => pedidosyaApi.decryptCredential(encrypted.trim()), (r) => (r.saved
    ? `Credencial guardada (usuario ${r.settings.middleware_username})`
    : 'Mensaje descifrado. No reconocí usuario y contraseña: cargalos abajo.'))
    .then((r) => { if (r) { setDecrypted(r.saved ? null : r.text); setEncrypted('') } })

  const saveFields = (names, ok) => {
    const body = {}
    names.forEach((n) => { if (form[n] !== undefined) body[n] = form[n].trim() })
    if (!Object.keys(body).length) return
    act(() => pedidosyaApi.saveSettings(body), ok).then((r) => {
      if (r) setForm((f) => Object.fromEntries(Object.entries(f).filter(([k]) => !names.includes(k))))
    })
  }

  return (
    <div className="max-w-3xl space-y-5">
      <h1 className="text-3xl">PedidosYa</h1>
      <p className="text-sm text-gray-600">
        Los pedidos que aceptás en la tablet de PedidosYa entran solos al POS: van a cocina, descuentan stock y quedan cobrados.
      </p>
      {settings.missing.length > 0 && (
        <p className="rounded-lg bg-red-50 p-3 text-red-800">Falta: {settings.missing.join(', ')}</p>
      )}
      {message && (
        <p className={`rounded-lg p-3 ${message.ok ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'}`}>{message.text}</p>
      )}

      <section className={card}>
        <h2 className="text-lg font-semibold">1. Clave PGP</h2>
        <p className="text-sm text-gray-600">
          PedidosYa la pide para mandarte la credencial cifrada. La clave privada queda guardada en Galia y nunca se muestra.
        </p>
        {settings.pgp_public_key ? (
          <>
            <textarea readOnly rows={8} className={`${input} font-mono text-xs`} value={settings.pgp_public_key}
              onFocus={(e) => e.target.select()} />
            <div className="flex gap-2">
              <button type="button" className={primary} onClick={copyKey}>Copiar clave pública</button>
              <button type="button" className={secondary} disabled={busy} onClick={generateKey}>Generar otra</button>
            </div>
          </>
        ) : (
          <button type="button" className={primary} disabled={busy} onClick={generateKey}>
            {busy ? 'Generando…' : 'Generar clave PGP'}
          </button>
        )}
      </section>

      <section className={card}>
        <h2 className="text-lg font-semibold">2. Credencial de PedidosYa</h2>
        <p className="text-sm text-gray-600">
          Usuario: {settings.middleware_username ?? '—'} · Contraseña: {settings.has_middleware_password ? 'cargada' : 'falta'}
        </p>
        <label className="block text-sm">Pegá el mensaje cifrado que te mandaron por mail
          <textarea rows={6} className={`${input} font-mono text-xs`} value={encrypted}
            onChange={(e) => setEncrypted(e.target.value)} placeholder="-----BEGIN PGP MESSAGE-----" />
        </label>
        <button type="button" className={primary} disabled={busy || !encrypted.trim() || !settings.pgp_public_key} onClick={decrypt}>
          Descifrar y guardar
        </button>
        {decrypted && <pre className="whitespace-pre-wrap rounded bg-gray-100 p-2 text-xs">{decrypted}</pre>}
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="block text-sm">Usuario
            <input className={input} autoComplete="off" value={field('middleware_username')} onChange={setField('middleware_username')} />
          </label>
          <label className="block text-sm">Contraseña
            <input type="password" className={input} autoComplete="off" value={field('middleware_password')} onChange={setField('middleware_password')} />
          </label>
        </div>
        <button type="button" className={secondary} disabled={busy}
          onClick={() => saveFields(['middleware_username', 'middleware_password'], 'Credencial guardada')}>
          Guardar a mano
        </button>
      </section>

      <section className={card}>
        <h2 className="text-lg font-semibold">3. Datos para PedidosYa</h2>
        <p className="text-sm">URL base del plugin (se la pasás a PedidosYa):</p>
        <p className="break-all rounded bg-gray-100 p-2 font-mono text-xs">{pluginUrl}</p>
        <label className="block text-sm">Código del local (remoteId)
          <input className={input} value={form.remote_id ?? settings.remote_id ?? ''} onChange={setField('remote_id')} />
        </label>
        <label className="block text-sm">Secreto de los avisos {settings.has_webhook_secret ? '(cargado)' : '(falta)'}
          <input type="password" autoComplete="off" className={input} value={field('webhook_secret')} onChange={setField('webhook_secret')} />
        </label>
        <button type="button" className={primary} disabled={busy}
          onClick={() => saveFields(['remote_id', 'webhook_secret'], 'Datos guardados')}>
          Guardar
        </button>
        <p className="text-xs text-gray-500">Los pedidos entran a nombre de {settings.operator_email ?? 'quien guarde esta configuración'}.</p>
      </section>

      <section className={card}>
        <h2 className="text-lg font-semibold">4. Medios de pago</h2>
        {[['online_payment_method_id', 'Pagado online (no entra al cajón)'], ['cash_payment_method_id', 'Pagado en efectivo (suma al cajón)']]
          .map(([name, label]) => (
            <label key={name} className="block text-sm">{label}
              <select className={input} value={settings[name] ?? ''} disabled={busy}
                onChange={(e) => act(() => pedidosyaApi.saveSettings({ [name]: e.target.value ? Number(e.target.value) : null }),
                  'Medio de pago guardado')}>
                <option value="">Elegí un medio</option>
                {methods.filter((m) => m.is_active).map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </label>
          ))}
        <p className="text-xs text-gray-500">Si no existe "PedidosYa online", crealo en Ajustes del POS → Medios de pago (tipo Otro).</p>
      </section>

      <section className={card}>
        <h2 className="text-lg font-semibold">5. Productos</h2>
        <p className="text-sm text-gray-600">
          Cada producto de PedidosYa (por su código, o por su nombre si no tiene) se descuenta como un producto de Galia.
          Lo que no esté mapeado entra igual, con su nombre, como &quot;Sin mapear&quot;.
        </p>
        <ul className="divide-y text-sm">
          {maps.map((m) => (
            <li key={m.id} className="flex items-center justify-between gap-2 py-2">
              <span><span className="font-mono">{m.pedidosya_code}</span>{m.pedidosya_name ? ` (${m.pedidosya_name})` : ''} → {m.product_name} · {m.variant_name}</span>
              <button type="button" className="text-red-700 underline" disabled={busy}
                onClick={() => act(() => pedidosyaApi.deleteProductMap(m.id), 'Mapeo borrado')}>Borrar</button>
            </li>
          ))}
        </ul>
        <div className="grid gap-2 sm:grid-cols-3">
          <input className={input} placeholder="Código en PedidosYa" value={newMap.pedidosya_code}
            onChange={(e) => setNewMap({ ...newMap, pedidosya_code: e.target.value })} />
          <input className={input} placeholder="Nombre (opcional)" value={newMap.pedidosya_name}
            onChange={(e) => setNewMap({ ...newMap, pedidosya_name: e.target.value })} />
          <select className={input} value={newMap.product_variant_id}
            onChange={(e) => setNewMap({ ...newMap, product_variant_id: e.target.value })}>
            <option value="">Producto de Galia</option>
            {variants.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
          </select>
        </div>
        <button type="button" className={secondary} disabled={busy || !newMap.pedidosya_code.trim() || !newMap.product_variant_id}
          onClick={() => act(() => pedidosyaApi.saveProductMap({ ...newMap, product_variant_id: Number(newMap.product_variant_id) }),
            'Producto mapeado').then((r) => r && setNewMap({ pedidosya_code: '', pedidosya_name: '', product_variant_id: '' }))}>
          Agregar
        </button>
      </section>

      <section className={card}>
        <h2 className="text-lg font-semibold">6. Encender</h2>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={settings.enabled} disabled={busy}
            onChange={(e) => act(() => pedidosyaApi.saveSettings({ enabled: e.target.checked }),
              e.target.checked ? 'Integración prendida' : 'Integración apagada')} />
          Recibir los pedidos de PedidosYa en el POS
        </label>
        {events.length > 0 && (
          <>
            <h3 className="pt-2 text-sm font-semibold">Últimos avisos</h3>
            <ul className="divide-y text-xs">
              {events.slice(0, 20).map((ev) => (
                <li key={ev.id} className="py-1">
                  {new Date(ev.received_at + 'Z').toLocaleString('es-AR')} · {ev.kind === 'order' ? 'Pedido' : `Estado ${ev.status ?? ''}`}
                  {ev.order_token ? ` · ${ev.order_token}` : ''}
                  {ev.sale_id ? ` · venta ${ev.sale_id}` : ''}
                  {ev.error && <span className="text-red-700"> · {ev.error}</span>}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  )
}
