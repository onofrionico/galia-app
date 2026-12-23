import { useCallback, useEffect, useRef, useState } from 'react'
import QRCode from 'qrcode'
import { ApiError, cafecitosApi } from './api'
import { REFERRAL_OPTIONS, profileBody, reachable, scheduleNote } from './labels'
import { clearToken, getToken, setToken } from './session'

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID
const GSI_SRC = 'https://accounts.google.com/gsi/client'

function loadGoogle() {
  if (window.google?.accounts?.id) return Promise.resolve(window.google)
  return new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = GSI_SRC
    script.async = true
    script.onload = () => resolve(window.google)
    script.onerror = () => reject(new Error('No se pudo cargar Google'))
    document.head.appendChild(script)
  })
}

function GoogleButton({ onCredential }) {
  const ref = useRef(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return // sin Google configurado queda solo el ingreso con mail
    loadGoogle().then((google) => {
      google.accounts.id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: (r) => onCredential(r.credential) })
      google.accounts.id.renderButton(ref.current, { theme: 'outline', size: 'large', text: 'signin_with', locale: 'es' })
    }).catch(() => setError('No se pudo cargar el ingreso con Google.'))
  }, [onCredential])
  if (!GOOGLE_CLIENT_ID) return null
  return (
    <div className="flex flex-col items-center gap-2">
      <div ref={ref} aria-label="Entrar con Google" />
      {error && <p className="text-sm text-coral">{error}</p>}
    </div>
  )
}

const field = 'w-full rounded-full border border-plum/20 bg-white px-4 py-2'

function ProfileFields({ values, onChange, withName }) {
  const set = (key) => (e) => onChange({ ...values, [key]: e.target.value })
  return (
    <>
      {withName && (
        <div className="grid grid-cols-2 gap-2">
          <input aria-label="Nombre" placeholder="Nombre" value={values.firstName} onChange={set('firstName')} required maxLength={100} className={field} autoComplete="given-name" />
          <input aria-label="Apellido" placeholder="Apellido" value={values.lastName} onChange={set('lastName')} required maxLength={100} className={field} autoComplete="family-name" />
        </div>
      )}
      <label className="block text-sm">
        <span className="font-medium text-plum">Tu cumpleaños</span> <span className="text-plum-light">(opcional, para saludarte ese día)</span>
        <input type="date" value={values.birthDate} onChange={set('birthDate')} max={new Date().toISOString().slice(0, 10)} className={`${field} mt-1`} autoComplete="bday" />
      </label>
      <label className="block text-sm">
        <span className="font-medium text-plum">¿Cómo nos conociste?</span>
        <select value={values.referral} onChange={set('referral')} className={`${field} mt-1`}>
          <option value="">Elegí una opción</option>
          {REFERRAL_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </label>
      <label className="block text-sm">
        <span className="font-medium text-plum">Teléfono</span> <span className="text-plum-light">(opcional)</span>
        <input value={values.phone} onChange={set('phone')} inputMode="tel" maxLength={30} className={`${field} mt-1`} autoComplete="tel" />
      </label>
    </>
  )
}

const EMPTY_PROFILE = { firstName: '', lastName: '', birthDate: '', referral: '', phone: '' }

function Welcome({ onLoggedIn }) {
  // step: 'start' → (mail) 'code' → 'profile' si es la primera vez. Con Google va de 'start' a 'profile'.
  const [step, setStep] = useState('start')
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [google, setGoogle] = useState(null) // { credential } si entró con Google
  const [profile, setProfile] = useState(EMPTY_PROFILE)
  const [terms, setTerms] = useState(false)
  const [promo, setPromo] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const run = useCallback(async (fn) => {
    setError('')
    setBusy(true)
    try { await fn() } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.body?.needs_terms) {
        if (err.body.first_name) setProfile((p) => ({ ...p, firstName: err.body.first_name }))
        setStep('profile')
      } else {
        setError(err.message)
      }
    } finally { setBusy(false) }
  }, [])

  const enter = useCallback(({ token }) => { setToken(token); onLoggedIn() }, [onLoggedIn])

  const onGoogle = useCallback((credential) => {
    setGoogle({ credential })
    run(async () => enter(await cafecitosApi.loginWithGoogle(credential)))
  }, [run, enter])

  const sendCode = () => run(async () => {
    const { email: normalized } = await cafecitosApi.sendEmailCode(email)
    setEmail(normalized)
    setGoogle(null)
    setCode('')
    setStep('code')
    setNotice(`Te mandamos un código a ${normalized}. Revisá también el spam.`)
  })

  const verify = () => run(async () => enter(await cafecitosApi.verifyEmailCode(email, code)))

  const register = () => run(async () => {
    const extra = { accept_terms: true, promo_opt_in: promo, ...profileBody(profile) }
    if (google) {
      enter(await cafecitosApi.loginWithGoogle(google.credential, extra))
    } else {
      enter(await cafecitosApi.verifyEmailCode(email, code,
        { ...extra, first_name: profile.firstName.trim(), last_name: profile.lastName.trim() }))
    }
  })

  return (
    <section className="mt-6 rounded-3xl bg-white/70 p-6 text-center shadow-sm">
      <h2 className="font-display text-3xl uppercase text-plum">Mis cafecitos</h2>
      {step !== 'profile' && (
        <p className="mt-2 text-plum-light">
          Cada compra en Galia suma cafecitos. Juntalos y canjealos por premios en la caja.
        </p>
      )}

      {step === 'start' && (
        <div className="mt-5 space-y-4">
          <GoogleButton onCredential={onGoogle} />
          {GOOGLE_CLIENT_ID && (
            <div className="flex items-center gap-3 text-sm text-plum-light">
              <span className="h-px flex-1 bg-plum/15" />o con tu mail<span className="h-px flex-1 bg-plum/15" />
            </div>
          )}
          <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); sendCode() }}>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="tu@mail.com"
              aria-label="Tu mail" autoComplete="email" className={field} />
            <button type="submit" disabled={busy || !email} className="w-full rounded-full bg-plum py-3 font-bold text-cream disabled:opacity-40">
              Mandame un código
            </button>
            <p className="text-xs text-plum-light">Sin contraseñas: te llega un código de 6 números.</p>
          </form>
        </div>
      )}

      {step === 'code' && (
        <form className="mt-5 space-y-3" onSubmit={(e) => { e.preventDefault(); verify() }}>
          {notice && <p className="text-sm text-plum">{notice}</p>}
          <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} inputMode="numeric"
            autoComplete="one-time-code" aria-label="Código" placeholder="······" required
            className={`${field} text-center font-display text-3xl tracking-[0.5em]`} />
          <button type="submit" disabled={busy || code.length !== 6} className="w-full rounded-full bg-plum py-3 font-bold text-cream disabled:opacity-40">
            Entrar
          </button>
          <div className="flex justify-between text-sm">
            <button type="button" className="text-plum underline" onClick={() => { setStep('start'); setNotice('') }}>Cambiar mail</button>
            <button type="button" className="text-plum underline" disabled={busy} onClick={sendCode}>Reenviar código</button>
          </div>
        </form>
      )}

      {step === 'profile' && (
        <form className="mt-4 space-y-3 text-left" onSubmit={(e) => { e.preventDefault(); register() }}>
          <p className="font-medium text-plum">
            ¡Hola{profile.firstName ? `, ${profile.firstName}` : ''}! Contanos un poco de vos:
          </p>
          <ProfileFields values={profile} onChange={setProfile} withName={!google} />
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} className="mt-1" required />
            <span>Acepto los términos del programa de cafecitos y que Galia guarde mis datos para usarlo.</span>
          </label>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={promo} onChange={(e) => setPromo(e.target.checked)} className="mt-1" />
            <span>Quiero recibir promociones por mail (opcional).</span>
          </label>
          <button type="submit" disabled={!terms || busy} className="w-full rounded-full bg-plum py-3 font-bold text-cream disabled:opacity-40">
            Crear mi cuenta
          </button>
        </form>
      )}
      {error && <p className="mt-3 text-sm text-coral">{error}</p>}
    </section>
  )
}

function MyData({ me, onSaved }) {
  const initial = { ...EMPTY_PROFILE, phone: me.phone || '', birthDate: me.birth_date || '', referral: me.referral_source || '' }
  const [values, setValues] = useState(initial)
  const [open, setOpen] = useState(!me.profile_complete)
  const [saved, setSaved] = useState('')
  const [error, setError] = useState('')

  const save = async (e) => {
    e.preventDefault()
    setError('')
    try {
      // Mandamos los tres campos aunque estén vacíos para poder borrarlos.
      await cafecitosApi.updateMe({ phone: values.phone.trim(), birth_date: values.birthDate || null,
        referral_source: values.referral || null })
      setSaved('¡Guardado, gracias!')
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section className="rounded-3xl bg-white/70 p-5">
      <button type="button" className="flex w-full items-center justify-between font-bold text-plum" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span>{me.profile_complete ? 'Mis datos' : 'Completá tus datos'}</span><span aria-hidden="true">{open ? '−' : '+'}</span>
      </button>
      {!me.profile_complete && !open && <p className="text-sm text-plum-light">Contanos tu cumpleaños y cómo nos conociste.</p>}
      {open && (
        <form onSubmit={save} className="mt-3 space-y-3">
          <ProfileFields values={values} onChange={(v) => { setValues(v); setSaved('') }} withName={false} />
          <button type="submit" className="w-full rounded-full bg-plum py-2 font-bold text-cream">Guardar</button>
          {saved && <p className="text-sm text-plum-light">{saved}</p>}
          {error && <p className="text-sm text-coral">{error}</p>}
        </form>
      )}
    </section>
  )
}

// Nombre del premio y, si tiene, los días y horarios en que se canjea.
function RewardName({ reward }) {
  const note = scheduleNote(reward)
  return (
    <span>
      {reward.name}
      {note && <span className="block text-xs text-plum-light">{note}</span>}
    </span>
  )
}

function Wallet({ onLogout }) {
  const [state, setState] = useState({ status: 'loading' })
  const [qr, setQr] = useState('')

  const load = useCallback(async () => {
    try {
      const [me, movements, rewards] = await Promise.all([cafecitosApi.me(), cafecitosApi.movements(), cafecitosApi.rewards()])
      setState({ status: 'ready', me, movements, rewards })
      setQr(me.show_qr
        ? await QRCode.toDataURL(me.qr_token, { margin: 1, width: 240, color: { dark: '#43203A', light: '#FFFFFF' } })
        : '')
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) onLogout()
      else setState({ status: 'error', message: err.message })
    }
  }, [onLogout])

  useEffect(() => { load() }, [load])

  if (state.status === 'loading') return <p className="mt-10 text-center text-plum-light">Cargando…</p>
  if (state.status === 'error') return <p className="mt-10 text-center text-coral">{state.message}</p>
  const { me, movements, rewards } = state
  const { available, next } = reachable(me.balance, rewards)

  return (
    <div className="mt-6 space-y-5">
      <section className="rounded-3xl bg-white/80 p-6 text-center shadow-sm">
        <p className="text-plum-light">Hola, {me.first_name || 'cliente'}</p>
        <p className="font-display text-6xl text-plum">{me.balance} <span aria-hidden="true">☕</span></p>
        <p className="text-plum-light">cafecitos</p>
        {qr ? (
          <>
            <img src={qr} alt="Tu código QR para la caja" className="mx-auto mt-4 h-56 w-56 rounded-xl" />
            <p className="mt-2 text-sm text-plum-light">Mostralo en la caja</p>
          </>
        ) : (
          <p className="mt-3 text-sm text-plum-light">Para sumar o canjear, decí tu nombre, teléfono o mail en la caja.</p>
        )}
      </section>

      <section className="rounded-3xl bg-white/70 p-5">
        <h3 className="font-bold text-plum">Te alcanza para</h3>
        {available.length === 0 && <p className="text-sm text-plum-light">Todavía nada, ¡seguí sumando!</p>}
        <ul className="mt-1 space-y-1">
          {available.map((r) => (
            <li key={r.name} className="flex justify-between gap-3">
              <RewardName reward={r} /><span className="whitespace-nowrap">{r.cost} ☕</span>
            </li>
          ))}
          {next.map(({ reward, missing }) => (
            <li key={reward.name} className="flex justify-between gap-3 text-plum-light/70">
              <RewardName reward={reward} /><span className="whitespace-nowrap">{reward.cost} ☕ · faltan {missing}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="rounded-3xl bg-white/70 p-5">
        <h3 className="font-bold text-plum">Movimientos</h3>
        {movements.length === 0 && <p className="text-sm text-plum-light">Sin movimientos todavía.</p>}
        <ul className="mt-1 space-y-1 text-sm">
          {movements.map((m, i) => (
            <li key={`${m.date}-${i}`} className="flex justify-between">
              <span>{m.date.split('-').reverse().slice(0, 2).join('/')} · {m.label}</span>
              <span className={m.amount < 0 ? 'text-coral' : 'text-plum'}>{m.amount > 0 ? `+${m.amount}` : m.amount}</span>
            </li>
          ))}
        </ul>
      </section>

      <MyData me={me} onSaved={load} />

      <button type="button" onClick={onLogout} className="w-full text-sm text-plum-light underline">Cerrar sesión</button>
    </div>
  )
}

export default function CafecitosApp() {
  const [loggedIn, setLoggedIn] = useState(Boolean(getToken()))
  const logout = useCallback(() => { clearToken(); setLoggedIn(false) }, [])
  return (
    <main className="mx-auto min-h-screen max-w-md px-5 pb-10">
      <header className="pt-8 text-center">
        <a href="/"><img src="/brand/logo.png" alt="Galia" className="mx-auto h-20 w-auto" /></a>
      </header>
      {loggedIn ? <Wallet onLogout={logout} /> : <Welcome onLoggedIn={() => setLoggedIn(true)} />}
      <p className="mt-8 text-center"><a href="/" className="text-sm text-plum underline">Ver la carta</a></p>
    </main>
  )
}
