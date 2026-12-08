import { useState } from 'react'
import Modal from '../ui/Modal'
import { btn } from '../ui/buttons'
import { formatQuantity } from '../utils/money'

// Nota de un ítem para la comanda (no sale en la precuenta ni en el ticket).
// Si el ítem ya estaba confirmado, al guardar se imprime un aviso con la nota en su estación.
export default function ItemNoteModal({ item, busy, onSave, onClose }) {
  const [note, setNote] = useState(item.note ?? '')
  const confirmed = item.status === 'confirmed'
  const submit = () => onSave(note.trim() || null)

  const footer = (
    <div className="flex justify-end gap-2">
      {item.note && (
        <button type="button" className={btn('secondary', 'mr-auto')} onClick={() => onSave(null)} disabled={busy}>
          Quitar nota
        </button>
      )}
      <button type="button" className={btn('secondary')} onClick={onClose}>Volver</button>
      <button type="button" className={btn('primary')} onClick={submit} disabled={busy}>Guardar</button>
    </div>
  )

  return (
    <Modal title={`Nota · ${formatQuantity(item.quantity)} × ${item.product_name}`} onClose={onClose} size="sm" footer={footer}>
      <label className="block">
        <span className="text-sm font-medium text-gray-700">Nota para la comanda</span>
        <input autoFocus value={note} onChange={(e) => setNote(e.target.value)} maxLength={255} enterKeyHint="done"
          placeholder="Ej.: bien caliente"
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !busy) {
              event.preventDefault()
              submit()
            }
          }}
          className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-galia-plum focus:outline-none" />
      </label>
      {confirmed && (
        <p className="mt-2 text-xs text-gray-500">El ítem ya se mandó: al guardar se imprime la nota en su estación.</p>
      )}
    </Modal>
  )
}
