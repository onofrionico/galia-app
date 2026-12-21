// Opciones del desplegable Medio de pago al cargar o editar una venta en Ventas.
// `methods` son los nombres que devuelve /sales/payment-methods (medios activos del POS y 'Mixto').
// Si la venta ya tenía un medio que no está en la lista (por ejemplo, un nombre que traía Fudo),
// se agrega como opción para que se vea y se pueda guardar sin cambiarlo.
export function paymentMethodOptions(methods = [], current = '') {
  const options = methods.map((name) => ({ value: name, label: name === 'Mixto' ? 'Mixto (varios medios)' : name }))
  const value = (current || '').trim()
  if (value && !methods.includes(value)) {
    options.push({ value, label: `${value} (cargado antes)` })
  }
  return options
}
