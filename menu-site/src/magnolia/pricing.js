// Estimación para mostrar en la landing. El backend recalcula y es el que manda.
export function estimate(event, guests) {
  const pairings = guests.filter((g) => g.pairing).length
  const total = guests.length * Number(event.menu_price) + pairings * Number(event.pairing_price)
  const deposit = Math.ceil((total * Number(event.deposit_percent)) / 100)
  return { total, deposit, pairings }
}

// Formato de la marca Galia: signo y sin punto de miles ($62500).
export function money(value) {
  const amount = Number(value) || 0
  return `$${Number.isInteger(amount) ? amount : amount.toFixed(2)}`
}
