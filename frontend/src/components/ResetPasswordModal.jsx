import { useState } from 'react'
import employeeService from '../services/employeeService'

// El admin le asigna una contraseña nueva a un empleado que no puede ingresar.
const ResetPasswordModal = ({ employee, onClose }) => {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [done, setDone] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (password.length < 6) {
      setError('La contraseña debe tener al menos 6 caracteres')
      return
    }
    setSaving(true)
    setError('')
    try {
      await employeeService.resetPassword(employee.id, password)
      setDone(true)
    } catch (err) {
      setError(err.response?.data?.error || 'No se pudo actualizar la contraseña')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-6 max-w-md w-full mx-4">
        <h3 className="text-lg font-semibold text-gray-900 mb-2">Resetear contraseña</h3>
        <p className="text-sm text-gray-600 mb-4">
          {employee.full_name} ingresa con el email <strong className="break-all">{employee.email}</strong>.
        </p>

        {done ? (
          <>
            <div className="rounded-md bg-green-50 p-3 mb-4 text-sm text-green-800">
              Listo. Pasale a {employee.first_name || employee.full_name} el email de arriba y la contraseña nueva.
              Puede cambiarla desde "Mi Perfil".
            </div>
            <div className="flex justify-end">
              <button onClick={onClose} className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700">
                Cerrar
              </button>
            </div>
          </>
        ) : (
          <form onSubmit={handleSubmit}>
            <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="new-password">
              Contraseña nueva
            </label>
            <input
              id="new-password"
              type="text"
              autoComplete="off"
              autoCapitalize="none"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Mínimo 6 caracteres"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
            />
            {error && <p className="text-red-600 text-sm mt-2">{error}</p>}
            <div className="flex justify-end gap-3 mt-6">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
              >
                {saving ? 'Guardando...' : 'Guardar contraseña'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}

export default ResetPasswordModal
