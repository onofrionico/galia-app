// Aviso de Mis cafecitos que aparece al abrir la carta.
// Sale una sola vez por dispositivo: no vuelve si la persona ya lo cerró, ya fue a registrarse
// o ya tiene sesión de Mis cafecitos en este navegador.
const SEEN_KEY = 'galia.carta.cafecitosPromo'
const TOKEN_KEY = 'galia.cafecitos.token' // el mismo que usa src/cafecitos/session.js

function read(storage, key) {
  try {
    return storage?.getItem(key) ?? null
  } catch {
    return null
  }
}

export function shouldShowCafecitosPromo(storage = globalThis.localStorage) {
  return !read(storage, SEEN_KEY) && !read(storage, TOKEN_KEY)
}

export function markCafecitosPromoSeen(storage = globalThis.localStorage) {
  try {
    storage?.setItem(SEEN_KEY, new Date().toISOString())
  } catch {
    // sin almacenamiento (modo privado): vuelve a salir en la próxima visita, no pasa nada
  }
}
