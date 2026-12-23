import { useCallback, useEffect, useRef, useState } from 'react'
import QRCode from 'qrcode'
import { ApiError, cafecitosApi } from './api'
import { REFERRAL_OPTIONS, availableNow, nextGoal, profileBody, reachable, scheduleNote, stamps } from './labels'
import { clearToken, getToken, setToken } from './session'

// Diseño "tarjeta de sellos" con la paleta de Galia 2: bordó (mg-plum), lima, salmón, crema y beige.
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID
const GSI_SRC = 'https://accounts.google.com/gsi/client'
const LIMA = 'bg-[#DDD61F]'
const CREMA = 'bg-[#F9F9F9]'
const BEIGE = 'bg-[#EFE9DC]'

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

function CupIcon({ className = 'h-6 w-6' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={className}>
      <path d="M4 9h13v5a6 6 0 0 1-6 6h-1a6 6 0 0 1-6-6z" />
      <path d="M17 11h1.5a2.5 2.5 0 0 1 0 5H17" />
      <path d="M9 3c-.8 1 .8 2 0 3M13 3c-.8 1 .8 2 0 3" />
    </svg>
  )
}

function QrIcon({ className = 'h-6 w-6' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true" className={className}>
      <rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" />
      <rect x="3" y="14" width="7" height="7" rx="1" /><path d="M14 14h3v3M21 14v7h-7v-3" />
    </svg>
  )
}

function GoogleButton({ onCredential }) {
  const ref = useRef(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return // sin Google configurado queda solo el ingreso con mail
    loadGoogle().then((google) => {
      google.accounts.id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: (r) => onCredential(r.credential) })
      google.accounts.id.renderButton(ref.current, { theme: 'outline', size: 'large', shape: 'pill', text: 'continue_with', locale: 'es' })
    }).catch(() => setError('No se pudo cargar el ingreso con Google.'))
  }, [onCredential])
  if (!GOOGLE_CLIENT_ID) return null
  return (
    <div className="flex flex-col items-center gap-2">
      <div ref={ref} aria-label="Seguir con Google" />
      {error && <p className="text-sm">{error}</p>}
    </div>
  )
}

const field = 'w-full rounded-full border border-mg-plum/30 bg-[#F9F9F9] px-4 py-3 text-base text-mg-plum'
const primary = 'w-full rounded-full bg-mg-plum py-3.5 font-medium text-[#F9F9F9] disabled:opacity-40'
const sectionTitle = 'font-display text-[28px] leading-tight'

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
        <span className="font-medium">Tu cumpleaños</span> <span className="opacity-85">(opcional, para saludarte ese día)</span>
        <input type="date" value={values.birthDate} onChange={set('birthDate')} max={new Date().toISOString().slice(0, 10)} className={`${field} mt-1`} autoComplete="bday" />
      </label>
      <label className="block text-sm">
        <span className="font-medium">¿Cómo nos conociste?</span>
        <select value={values.referral} onChange={set('referral')} className={`${field} mt-1`}>
          <option value="">Elegí una opción</option>
          {REFERRAL_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </label>
      <label className="block text-sm">
        <span className="font-medium">Teléfono</span> <span className="opacity-85">(opcional)</span>
        <input value={values.phone} onChange={set('phone')} inputMode="tel" maxLength={30} className={`${field} mt-1`} autoComplete="tel" />
      </label>
    </>
  )
}

const EMPTY_PROFILE = { firstName: '', lastName: '', birthDate: '', referral: '', phone: '' }

const STEPS = [
  { title: 'Comprás en Galia', text: 'y decís tu nombre o mostrás tu QR en la caja.' },
  { title: 'Juntás cafecitos', text: 'que se van sellando en tu tarjeta.' },
  { title: 'Los canjeás', text: 'por premios en la caja.' },
]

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
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-b-[32px] bg-mg-plum px-6 pb-6 pt-5 text-[#F9F9F9]">
        <div className="flex items-start justify-between gap-4">
          <a href="/"><img src="/magnolia/galia-crema.png" alt="Galia Café" className="h-10 w-auto" /></a>
          <p className="text-right text-[10px] uppercase leading-relaxed tracking-[0.25em] text-[#EFE9DC]">Un lugar<br />para todos</p>
        </div>
        <h1 className="mt-6 font-display text-[56px] uppercase leading-none">Mis cafecitos</h1>
        <p className="mt-2.5 text-base font-light leading-relaxed">
          Cada compra suma cafecitos. Juntalos y canjealos por premios en la caja.
        </p>
        {step === 'start' && (
          <img src="/brand/cafecitos-espresso.svg" alt="" aria-hidden="true" className="mx-auto -mb-2.5 mt-1 w-56" />
        )}
      </section>

      {step === 'start' && (
        <section className="mx-5 space-y-3.5">
          <h2 className={sectionTitle}>Cómo funciona</h2>
          <ol className="space-y-3.5">
            {STEPS.map((s, i) => (
              <li key={s.title} className="flex items-start gap-3.5">
                <span className={`flex h-9 w-9 flex-none items-center justify-center rounded-full font-display text-lg ${BEIGE}`}>{i + 1}</span>
                <p className="pt-1.5 text-[15px] leading-snug"><strong className="font-semibold">{s.title}</strong> {s.text}</p>
              </li>
            ))}
          </ol>
        </section>
      )}

      <section className="mx-5 space-y-3 rounded-3xl bg-white p-5 shadow-[0_1px_0_#EFE9DC]">
        {step === 'start' && (
          <>
            <h2 className="text-[17px] font-semibold">Entrá o creá tu cuenta</h2>
            <GoogleButton onCredential={onGoogle} />
            {GOOGLE_CLIENT_ID && (
              <div className="flex items-center gap-3 text-[13px] opacity-85">
                <span className={`h-px flex-1 ${BEIGE}`} />o con tu mail<span className={`h-px flex-1 ${BEIGE}`} />
              </div>
            )}
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); sendCode() }}>
              <label className="block text-[13px] font-medium">Tu mail
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="tu@mail.com"
                  autoComplete="email" className={`${field} mt-1.5`} />
              </label>
              <button type="submit" disabled={busy || !email} className={primary}>Mandame un código</button>
              <p className="text-center text-xs opacity-85">Sin contraseñas: te llega un código de 6 números.</p>
            </form>
          </>
        )}

        {step === 'code' && (
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); verify() }}>
            {notice && <p className="text-sm">{notice}</p>}
            <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} inputMode="numeric"
              autoComplete="one-time-code" aria-label="Código" placeholder="······" required
              className={`${field} text-center font-display text-3xl tracking-[0.5em]`} />
            <button type="submit" disabled={busy || code.length !== 6} className={primary}>Entrar</button>
            <div className="flex justify-between text-sm">
              <button type="button" className="py-2 underline" onClick={() => { setStep('start'); setNotice('') }}>Cambiar mail</button>
              <button type="button" className="py-2 underline" disabled={busy} onClick={sendCode}>Reenviar código</button>
            </div>
          </form>
        )}

        {step === 'profile' && (
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); register() }}>
            <p className="font-medium">
              ¡Hola{profile.firstName ? `, ${profile.firstName}` : ''}! Contanos un poco de vos:
            </p>
            <ProfileFields values={profile} onChange={setProfile} withName={!google} />
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} className="mt-1 accent-[#673b4c]" required />
              <span>Acepto los términos del programa de cafecitos y que Galia guarde mis datos para usarlo.</span>
            </label>
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" checked={promo} onChange={(e) => setPromo(e.target.checked)} className="mt-1 accent-[#673b4c]" />
              <span>Quiero recibir promociones por mail (opcional).</span>
            </label>
            <button type="submit" disabled={!terms || busy} className={primary}>Crear mi cuenta</button>
          </form>
        )}
        {error && <p role="alert" className="text-sm font-medium">{error}</p>}
      </section>
    </div>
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
    <section id="mis-datos" className="scroll-mt-4 rounded-3xl bg-white p-5 shadow-[0_1px_0_#EFE9DC]">
      <button type="button" className="flex min-h-[44px] w-full items-center justify-between gap-3 font-semibold" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span>{me.profile_complete ? 'Mis datos' : 'Completá tus datos'}</span>
        {!me.profile_complete && !open
          ? <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${LIMA}`}>Falta completar</span>
          : <span aria-hidden="true" className="text-xl">{open ? '−' : '+'}</span>}
      </button>
      {!me.profile_complete && !open && <p className="text-sm opacity-85">Contanos tu cumpleaños y cómo nos conociste.</p>}
      {open && (
        <form onSubmit={save} className="mt-3 space-y-3">
          <ProfileFields values={values} onChange={(v) => { setValues(v); setSaved('') }} withName={false} />
          <button type="submit" className={primary}>Guardar</button>
          {saved && <p className="text-sm">{saved}</p>}
          {error && <p role="alert" className="text-sm font-medium">{error}</p>}
        </form>
      )}
    </section>
  )
}

const plural = (n) => (n === 1 ? 'cafecito' : 'cafecitos')

// La tarjeta bordó con un sello por cafecito hacia el próximo premio.
function StampCard({ balance, rewards }) {
  const goal = nextGoal(balance, rewards)
  const top = rewards.reduce((max, r) => (r.cost > (max?.cost ?? 0) ? r : max), null)
  const target = goal?.reward ?? top
  const { total, filled } = stamps(balance, target?.cost)
  return (
    <section className="relative overflow-hidden rounded-3xl bg-mg-plum p-6 text-[#F9F9F9]">
      <img src="/brand/flower-lime.png" alt="" aria-hidden="true" className="absolute -right-7 -top-8 w-28 rotate-[18deg]" />
      <p className="text-[11px] uppercase tracking-[0.25em] text-[#EFE9DC]">Mis cafecitos</p>
      <p className="mt-1 flex items-baseline gap-2.5">
        <span className="font-display text-7xl leading-none">{balance}</span>
        <span className="text-base font-light">{plural(balance)}</span>
      </p>
      {total > 0 && (
        <ol aria-label={`${filled} de ${total} sellos`} className="mt-5 grid grid-cols-5 gap-2.5">
          {Array.from({ length: total }, (_, i) => (
            <li key={i} className={i < filled
              ? `flex aspect-square items-center justify-center rounded-full text-mg-plum ${LIMA}`
              : 'aspect-square rounded-full border-2 border-dashed border-[#EFE9DC]/60'}>
              {i < filled && <CupIcon />}
            </li>
          ))}
        </ol>
      )}
      <p className="mt-5 text-[15px] leading-relaxed">
        {goal && <>Te {goal.missing === 1 ? 'falta' : 'faltan'} <strong className="font-semibold text-[#DDD61F]">{goal.missing} {plural(goal.missing)}</strong> para tu <strong className="font-semibold uppercase">{goal.reward.name}</strong></>}
        {!goal && top && <>¡Te alcanza para todos los premios! Pedí el tuyo en la caja.</>}
        {!top && <>Pronto vas a ver acá los premios para canjear.</>}
      </p>
    </section>
  )
}

function CostTag({ cost, outline }) {
  return (
    <span className={`whitespace-nowrap rounded-full px-3 py-1 text-[13px] ${outline ? 'border border-mg-plum' : 'bg-mg-plum text-[#F9F9F9]'}`}>
      {cost} {plural(cost)}
    </span>
  )
}

function ReadyReward({ reward }) {
  const note = scheduleNote(reward)
  return (
    <li className="flex flex-col gap-2 rounded-[20px] bg-white px-[18px] py-4 shadow-[0_1px_0_#EFE9DC]">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-[15px] font-medium uppercase tracking-wide">{reward.name}</h3>
        <CostTag cost={reward.cost} />
      </div>
      {availableNow(reward)
        ? <span className={`self-start rounded-full px-2.5 py-0.5 text-xs font-medium ${LIMA}`}>Listo para canjear{note ? ` · ${note}` : ' hoy'}</span>
        : <span className={`self-start rounded-full px-2.5 py-0.5 text-xs ${BEIGE}`}>Hoy no se canjea{note ? ` · ${note}` : ''}</span>}
    </li>
  )
}

function NextReward({ reward, missing, balance }) {
  const note = scheduleNote(reward)
  const pct = Math.min(100, Math.round((balance / reward.cost) * 100))
  return (
    <li className="flex flex-col gap-2.5 rounded-[20px] bg-white px-[18px] py-4 shadow-[0_1px_0_#EFE9DC]">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-[15px] font-medium uppercase tracking-wide">{reward.name}</h3>
        <CostTag cost={reward.cost} outline />
      </div>
      <div className={`h-2 overflow-hidden rounded-full ${BEIGE}`} role="progressbar" aria-valuemin={0} aria-valuemax={reward.cost}
        aria-valuenow={Math.min(balance, reward.cost)} aria-label={`Progreso hacia ${reward.name}`}>
        <div className="h-full rounded-full bg-[#D98875]" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-[13px] opacity-85">Te {missing === 1 ? 'falta' : 'faltan'} {missing}{note ? ` · ${note}` : ''}</p>
    </li>
  )
}

function QrSheet({ qr, me, onClose }) {
  const closeRef = useRef(null)
  useEffect(() => {
    const previous = document.activeElement
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = previousOverflow
      if (previous && typeof previous.focus === 'function') previous.focus()
    }
  }, [onClose])
  return (
    <div onClick={onClose} className="fixed inset-0 z-50 flex items-center justify-center bg-mg-plum/60 p-4">
      <div role="dialog" aria-modal="true" aria-labelledby="qr-title" onClick={(e) => e.stopPropagation()}
        className="relative w-full max-w-sm rounded-[28px] bg-white p-6 text-center">
        <button ref={closeRef} type="button" onClick={onClose} aria-label="Cerrar"
          className={`absolute right-3 top-3 flex h-11 w-11 items-center justify-center rounded-full text-2xl leading-none ${BEIGE}`}>×</button>
        <p id="qr-title" className="mt-2 font-display text-[28px]">{me.first_name || 'Tu QR'}</p>
        <p className="text-sm">{me.balance} {plural(me.balance)}</p>
        <img src={qr} alt="Tu código QR para la caja" className="mx-auto mt-4 h-60 w-60" />
        <p className="mt-3 text-sm">Mostralo al pagar para sumar o canjear</p>
      </div>
    </div>
  )
}

function Wallet({ onLogout }) {
  const [state, setState] = useState({ status: 'loading' })
  const [qr, setQr] = useState('')
  const [showQr, setShowQr] = useState(false)
  const [allMovements, setAllMovements] = useState(false)

  const load = useCallback(async () => {
    try {
      const [me, movements, rewards] = await Promise.all([cafecitosApi.me(), cafecitosApi.movements(), cafecitosApi.rewards()])
      setState({ status: 'ready', me, movements, rewards })
      setQr(me.show_qr
        ? await QRCode.toDataURL(me.qr_token, { margin: 1, width: 480, color: { dark: '#673B4C', light: '#FFFFFF' } })
        : '')
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) onLogout()
      else setState({ status: 'error', message: err.message })
    }
  }, [onLogout])

  useEffect(() => { load() }, [load])
  const closeQr = useCallback(() => setShowQr(false), [])

  if (state.status === 'loading') return <p className="mt-10 text-center">Cargando…</p>
  if (state.status === 'error') return <p role="alert" className="mt-10 px-5 text-center font-medium">{state.message}</p>
  const { me, movements, rewards } = state
  const { available, next } = reachable(me.balance, rewards)
  const upcoming = [...next].sort((a, b) => a.reward.cost - b.reward.cost)
  const shown = allMovements ? movements : movements.slice(0, 3)
  const initial = (me.first_name || 'G').trim().charAt(0).toUpperCase()

  return (
    <div className="space-y-6 px-5 pt-5">
      <header className="flex items-center justify-between">
        <a href="/"><img src="/magnolia/galia-ciruela.png" alt="Galia Café" className="h-10 w-auto" /></a>
        <a href="#mis-datos" aria-label="Mis datos"
          className={`flex h-11 w-11 items-center justify-center rounded-full text-base font-semibold no-underline ${BEIGE}`}>{initial}</a>
      </header>
      <p className="text-lg font-light">Hola, <strong className="font-semibold">{me.first_name || 'cliente'}</strong></p>

      <StampCard balance={me.balance} rewards={rewards} />

      {qr ? (
        <button type="button" onClick={() => setShowQr(true)}
          className={`flex h-14 w-full items-center justify-center gap-2.5 rounded-full text-[17px] font-medium ${LIMA}`}>
          <QrIcon className="h-[22px] w-[22px]" />Mostrar mi QR en la caja
        </button>
      ) : (
        <p className={`rounded-[20px] px-[18px] py-4 text-sm ${BEIGE}`}>Para sumar o canjear, decí tu nombre, teléfono o mail en la caja.</p>
      )}

      {available.length > 0 && (
        <section className="space-y-3">
          <h2 className={sectionTitle}>Ya podés canjear</h2>
          <ul className="space-y-3">{available.map((r) => <ReadyReward key={r.name} reward={r} />)}</ul>
        </section>
      )}

      {upcoming.length > 0 && (
        <section className="space-y-3">
          <h2 className={sectionTitle}>Próximos premios</h2>
          <ul className="space-y-3">
            {upcoming.map(({ reward, missing }) => <NextReward key={reward.name} reward={reward} missing={missing} balance={me.balance} />)}
          </ul>
        </section>
      )}

      <section className={`rounded-[20px] p-[18px] ${BEIGE}`}>
        <div className="flex items-baseline justify-between">
          <h2 className="text-base font-semibold">{allMovements ? 'Movimientos' : 'Últimos movimientos'}</h2>
          {movements.length > 3 && (
            <button type="button" className="py-1 text-sm underline" onClick={() => setAllMovements(!allMovements)}>
              {allMovements ? 'Ver menos' : 'Ver todos'}
            </button>
          )}
        </div>
        {movements.length === 0 && <p className="mt-2 text-sm">Sin movimientos todavía.</p>}
        <ul className="mt-2.5 space-y-2 text-sm">
          {shown.map((m, i) => (
            <li key={`${m.date}-${i}`} className="flex justify-between gap-3">
              <span>{m.date.split('-').reverse().slice(0, 2).join('/')} · {m.label.charAt(0).toUpperCase() + m.label.slice(1)}</span>
              <strong className="font-semibold">{m.amount > 0 ? `+${m.amount}` : `−${Math.abs(m.amount)}`}</strong>
            </li>
          ))}
        </ul>
      </section>

      <MyData me={me} onSaved={load} />

      <footer className="flex justify-between text-sm">
        <a href="/" className="py-2 underline">Ver la carta</a>
        <button type="button" onClick={onLogout} className="py-2 underline">Cerrar sesión</button>
      </footer>

      {showQr && qr && <QrSheet qr={qr} me={me} onClose={closeQr} />}
    </div>
  )
}

export default function CafecitosApp() {
  const [loggedIn, setLoggedIn] = useState(Boolean(getToken()))
  const logout = useCallback(() => { clearToken(); setLoggedIn(false) }, [])
  return (
    <main className={`mx-auto min-h-screen max-w-md pb-10 font-poppins text-mg-plum ${CREMA}`}>
      {loggedIn ? <Wallet onLogout={logout} /> : <Welcome onLoggedIn={() => setLoggedIn(true)} />}
      {!loggedIn && <p className="mt-6 text-center"><a href="/" className="text-sm underline">Ver la carta</a></p>}
    </main>
  )
}
