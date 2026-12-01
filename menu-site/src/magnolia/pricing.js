// Estimación para mostrar en la landing. El backend recalcula y es el que manda.
export function estimate(event, guests) {
  const kids = guests.filter((g) => g.is_child).length
  const adults = guests.length - kids
  const pairings = guests.filter((g) => g.pairing && !g.is_child).length
  const total = adults * Number(event.menu_price) + pairings * Number(event.pairing_price)
    + (kids ? kids * Number(event.kids_menu_price) : 0)
  const deposit = Math.ceil((total * Number(event.deposit_percent)) / 100)
  return { total, deposit, pairings, adults, kids }
}

// Formato de la marca Galia: signo y sin punto de miles ($62500).
export function money(value) {
  const amount = Number(value) || 0
  return `$${Number.isInteger(amount) ? amount : amount.toFixed(2)}`
}
