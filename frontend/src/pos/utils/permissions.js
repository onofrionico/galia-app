const ACTIVE = ['open', 'billing']

export function posPermissions({ isAdmin = false, modules = [] } = {}) {
  const has = (name) => isAdmin || modules.includes(name)
  const pos = has('POS')
  const waiter = has('Camarero')
  return {
    pos,
    waiter,
    canUse: pos || waiter,
    charge: pos || has('Cobrar'),
    cancel: has('Anular'),
    discounts: has('Descuentos'),
    // Asociar cliente y canjear cafecitos: solo la caja.
    loyalty: pos,
    // Canjear un voucher (y quitarlo) lo hace quien cobra, sin necesitar el permiso de descuentos libres.
    vouchers: pos || has('Cobrar'),
    // Aplicar la seña de una reserva de la cena Magnolia: quien cobra.
    dinnerDeposit: pos || has('Cobrar'),
    // Mapeo de medios de pago de Fudo al arqueo: permiso propio (al principio, solo admin).
    fudoMap: has('POSFudoMap'),
  }
}

export function saleCounts(sale) {
  const items = sale?.items ?? []
  return {
    pending: items.filter((i) => i.status === 'pending').length,
    confirmed: items.filter((i) => i.status === 'confirmed').length,
  }
}

// Qué acciones muestra la UI para la venta. El backend valida igual.
export function saleActions(sale, perms) {
  const active = ACTIVE.includes(sale.status)
  const { pending, confirmed } = saleCounts(sale)
  const live = pending + confirmed
  return {
    addItems: sale.status === 'open',
    confirm: sale.status === 'open' && pending > 0,
    requestBill: sale.status === 'open' && sale.sale_type === 'salon' && live > 0,
    reopen: sale.status === 'billing',
    pay: perms.charge && active && live > 0 && sale.balance > 0,
    dinnerDeposit: Boolean(perms.dinnerDeposit) && active && live > 0 && sale.balance > 0,
    close: perms.charge && sale.status === 'billing' && sale.balance === 0,
    discount: active && confirmed > 0,
    move: active && sale.sale_type === 'salon',
    split: active && confirmed > 0 && sale.paid_total === 0,
    cancelSale: perms.cancel && active && sale.paid_total === 0,
    changeWaiter: perms.pos && active,
    history: perms.pos,
    cancelPayment: perms.cancel && ['billing', 'closed'].includes(sale.status),
    // Corregir el medio de un pago sin reabrir la venta (por ejemplo, cobrado en efectivo y cargado como MercadoPago).
    changePaymentMethod: perms.cancel && sale.status === 'closed',
    printBill: active && confirmed > 0,
    printReceipt: sale.status === 'closed',
    // Sin facturas, o con facturas de una razón social y pagos que le tocan a otra todavía sin facturar.
    invoice: perms.pos && sale.status === 'closed' && !sale.is_practice
      && (!sale.invoice || (Boolean(sale.invoice_remaining) && sale.invoice.status !== 'pending')),
    invoiceActions: perms.pos && Boolean(sale.invoice),
    cancelInvoice: perms.pos && perms.cancel && (sale.invoices ?? [sale.invoice]).some((i) => Boolean(i?.is_active)),
  }
}

export function itemActions(item, sale, perms) {
  const active = ACTIVE.includes(sale.status)
  return {
    remove: item.status === 'pending' && sale.status === 'open',
    // Los +/− de unidades: solo en la tanda pendiente (un canje no cambia de cantidad).
    quantity: item.status === 'pending' && sale.status === 'open' && !item.is_redemption,
    discount: item.status === 'confirmed' && active,
    cancel: perms.cancel && item.status === 'confirmed' && active,
    // La nota (para la comanda) se puede poner o cambiar aunque la tanda ya esté confirmada.
    note: item.status !== 'cancelled' && active,
  }
}
