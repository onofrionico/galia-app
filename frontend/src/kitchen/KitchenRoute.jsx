import { Link } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'

// La pantalla de cocina necesita el módulo Cocina (o ser admin). El backend lo valida igual.
export default function KitchenRoute({ children }) {
  const { loading, isAdmin, userModules } = useAuth()
  if (loading) return null
  if (!isAdmin() && !userModules.some((m) => m.name === 'Cocina')) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-neutral-900 p-6 text-center text-neutral-100">
        <div>
          <p className="text-2xl font-semibold">Este usuario no tiene acceso a la pantalla de cocina.</p>
          <p className="mt-2 text-neutral-400">Pedile al admin el permiso “Cocina”.</p>
          <Link to="/dashboard" className="mt-4 inline-block text-lg underline">Volver a Galia</Link>
        </div>
      </div>
    )
  }
  return children
}
