import { useState } from 'react'
import { authService } from '../services/authService'

const EMPTY = { current: '', next: '', confirm: '' }

// Cada usuario cambia su propia contraseña (p. ej. la temporal que le dio el admin).
const ChangePasswordCard = () => {
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)
  const [saving, setSaving] = useState(false)

  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value })

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSuccess(false)
    if (form.next.length < 6) return setError('La nueva contraseña debe tener al menos 6 caracteres')
    if (form.next !== form.confirm) return setError('Las contraseñas nuevas no coinciden')
    setSaving(true)
    try {
      await authService.changePassword(form.current, form.next)
      setForm(EMPTY)
      setSuccess(true)
    } catch (err) {
      setError(err.response?.data?.error || 'No se pudo cambiar la contraseña')
    } finally {
      setSaving(false)
    }
  }

  const inputClass = 'w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm md:text-base'

  return (
    <form onSubmit={handleSubmit} className="bg-white rounded-lg shadow-sm border border-gray-200 p-4 md:p-6 space-y-4">
      <h2 className="text-lg md:text-xl font-semibold text-gray-900">Cambiar contraseña</h2>
      {error && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {success && <div className="rounded-md bg-green-50 p-3 text-sm text-green-700">Contraseña actualizada</div>}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 md:gap-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="pw-current">Contraseña actual</label>
          <input id="pw-current" type="password" autoComplete="current-password" required
            value={form.current} onChange={update('current')} className={inputClass} />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="pw-next">Contraseña nueva</label>
          <input id="pw-next" type="password" autoComplete="new-password" required
            value={form.next} onChange={update('next')} className={inputClass} placeholder="Mínimo 6 caracteres" />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="pw-confirm">Repetir contraseña nueva</label>
          <input id="pw-confirm" type="password" autoComplete="new-password" required
            value={form.confirm} onChange={update('confirm')} className={inputClass} />
        </div>
      </div>
      <div className="flex justify-end">
        <button type="submit" disabled={saving}
          className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors disabled:opacity-50">
          {saving ? 'Guardando...' : 'Cambiar contraseña'}
        </button>
      </div>
    </form>
  )
}

export default ChangePasswordCard
