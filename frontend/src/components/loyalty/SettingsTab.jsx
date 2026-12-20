import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import loyaltyService from '../../services/loyaltyService'
import { ErrorText, button, input, loyaltyKeys, useLoyaltyMutation } from './shared'

export default function SettingsTab() {
  const { data: settings } = useQuery({ queryKey: loyaltyKeys.settings, queryFn: loyaltyService.getSettings })
  const [days, setDays] = useState('')
  const [showQr, setShowQr] = useState(false)
  const [welcome, setWelcome] = useState('')
  useEffect(() => {
    if (settings) {
      setDays(String(settings.active_days))
      setShowQr(Boolean(settings.show_qr))
      setWelcome(String(settings.welcome_cafecitos ?? 0))
    }
  }, [settings])
  const save = useLoyaltyMutation(() => loyaltyService.updateSettings({
    active_days: Number(days), show_qr: showQr, welcome_cafecitos: welcome === '' ? undefined : Number(welcome),
  }))
  return (
    <form className="max-w-md space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <label className="block">
        <span className="font-medium">Período de cliente activo</span>
        <span className="block text-sm text-gray-600">Un cliente es activo si vino al menos una vez en estos días.</span>
        <span className="mt-1 flex items-center gap-2">
          <input className={`${input} w-24`} type="number" min="1" max="365" value={days} onChange={(e) => setDays(e.target.value)} /> días
        </span>
      </label>
      <label className="block">
        <span className="font-medium">Cafecitos de regalo al registrarse</span>
        <span className="block text-sm text-gray-600">
          Cada cliente nuevo de "Mis cafecitos" los recibe una sola vez al crear su cuenta. Poné 0 para no regalar.
        </span>
        <span className="mt-1 flex items-center gap-2">
          <input className={`${input} w-24`} type="number" min="0" max="100" value={welcome} onChange={(e) => setWelcome(e.target.value)} /> cafecitos
        </span>
      </label>
      <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={showQr} onChange={(e) => setShowQr(e.target.checked)} />
        <span>
          <span className="font-medium">Mostrar el QR al cliente en "Mis cafecitos"</span>
          <span className="block text-sm text-gray-600">
            Activalo sólo si la caja tiene lector de QR. Apagado, el cliente ve que en la caja lo buscan por nombre, teléfono o mail.
          </span>
        </span>
      </label>
      <button type="submit" className={button(true)} disabled={save.isPending}>Guardar</button>
      {save.isSuccess && <p className="text-sm text-green-700">Guardado.</p>}
      <ErrorText>{save.errorText}</ErrorText>
    </form>
  )
}
