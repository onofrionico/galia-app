import { describe, expect, it } from 'vitest'
import { argentinaDate, dateTimeLabel, cashStatusLabel, closeTotals, closeValidation, liveCloseTotals, totalDifferenceLabel, countDifference, countRequired, differenceTone, argentinaLocalInput, localInputLabel, openedBeforeToday, toArgentinaIso } from './cashMath'

const methods = [
  { payment_method_id: 1, method_name: 'Efectivo', kind: 'cash', expected: 1900 },
  { payment_method_id: 2, method_name: 'Débito', kind: 'card', expected: 900 },
]

describe('countDifference', () => {
  it('resta lo esperado a lo contado y respeta el formato argentino', () => {
    expect(countDifference(1900, '1.850')).toBe(-50)
    expect(countDifference(900, '900,5')).toBe(0.5)
    expect(countDifference(900, '')).toBe(null)
    expect(countDifference(900, 'abc')).toBe(null)
  })
})

describe('differenceTone', () => {
  it('clasifica la diferencia', () => {
    expect(differenceTone(-1)).toBe('missing')
    expect(differenceTone(2)).toBe('over')
    expect(differenceTone(0)).toBe('even')
    expect(differenceTone(null)).toBe(null)
  })
})

describe('closeValidation', () => {
  it('exige el efectivo', () => {
    const result = closeValidation(methods, { 2: '900' }, '')
    expect(result.ok).toBe(false)
    expect(result.error).toBe('Cargá lo contado en efectivo')
  })

  it('exige lo contado en cada medio con algo esperado: no se completa con el esperado', () => {
    const result = closeValidation(methods, { 1: '1900' }, '')
    expect(result.ok).toBe(false)
    expect(result.error).toBe('Cargá lo contado en Débito')
    expect(closeValidation(methods, { 1: '1900', 2: '900' }, '')).toEqual({ ok: true, error: null, counts: [
      { payment_method_id: 1, counted: 1900 },
      { payment_method_id: 2, counted: 900 },
    ] })
  })

  it('un medio sin nada esperado puede quedar vacío', () => {
    const withEmpty = [...methods, { payment_method_id: 3, method_name: 'Transferencia', kind: 'transfer', expected: 0 }]
    expect(closeValidation(withEmpty, { 1: '1900', 2: '900' }, '').counts).toEqual([
      { payment_method_id: 1, counted: 1900 },
      { payment_method_id: 2, counted: 900 },
    ])
  })

  it('exige nota si hay diferencia', () => {
    expect(closeValidation(methods, { 1: '1850', 2: '900' }, '  ').error).toBe('Explicá la diferencia en la nota')
    expect(closeValidation(methods, { 1: '1850', 2: '900' }, 'Faltante').ok).toBe(true)
  })

  it('rechaza valores inválidos o negativos', () => {
    expect(closeValidation(methods, { 1: '1900', 2: 'x' }, '').error).toBe('Revisá lo contado en Débito')
    expect(closeValidation(methods, { 1: '-5', 2: '900' }, 'n').error).toBe('Revisá lo contado en Efectivo')
  })
})

describe('countRequired', () => {
  it('el efectivo y los medios con algo esperado son obligatorios', () => {
    expect(countRequired({ kind: 'cash', expected: 0 })).toBe(true)
    expect(countRequired({ kind: 'card', expected: 900 })).toBe(true)
    expect(countRequired({ kind: 'card', expected: -100 })).toBe(true)
    expect(countRequired({ kind: 'card', expected: 0 })).toBe(false)
  })
})

describe('closeTotals', () => {
  it('suma esperado, contado y diferencia de los conteos guardados', () => {
    expect(closeTotals([
      { expected: 1900, counted: 1850, difference: -50 },
      { expected: 900, counted: 1000, difference: 100 },
    ])).toEqual({ expected: 2800, counted: 2850, difference: 50 })
  })
})

describe('liveCloseTotals', () => {
  // El cierre real del 21/12: tres medios con diferencia y cuatro sin ventas que quedan vacíos.
  const day = [
    { payment_method_id: 1, method_name: 'Efectivo', kind: 'cash', expected: 180040 },
    { payment_method_id: 2, method_name: 'Cuenta DNI', kind: 'transfer', expected: 0 },
    { payment_method_id: 3, method_name: 'Getnet Santander', kind: 'card', expected: 334900 },
    { payment_method_id: 4, method_name: 'Débito', kind: 'card', expected: 0 },
    { payment_method_id: 5, method_name: 'MercadoPago', kind: 'qr', expected: 336800 },
  ]

  it('suma lo contado de todos los medios y da la diferencia total', () => {
    expect(liveCloseTotals(day, { 1: '172240', 3: '342762', 5: '366700' }))
      .toEqual({ expected: 851740, counted: 881702, difference: 29962 })
  })

  it('respeta el formato argentino y cuenta un medio sin ventas si se cargó', () => {
    expect(liveCloseTotals(day, { 1: '172.240', 2: '1.000,50', 3: '334900', 5: '336800' }))
      .toEqual({ expected: 851740, counted: 844940.5, difference: -6799.5 })
  })

  it('no da contado ni diferencia mientras falte un medio obligatorio', () => {
    expect(liveCloseTotals(day, { 1: '172240', 3: '342762' }))
      .toEqual({ expected: 851740, counted: null, difference: null })
    expect(liveCloseTotals(day, {})).toEqual({ expected: 851740, counted: null, difference: null })
  })

  it('no da contado ni diferencia con un valor inválido', () => {
    expect(liveCloseTotals(day, { 1: '172240', 3: 'abc', 5: '366700' }).difference).toBe(null)
  })

  it('da diferencia cero cuando todo coincide', () => {
    expect(liveCloseTotals(methods, { 1: '1900', 2: '900' })).toEqual({ expected: 2800, counted: 2800, difference: 0 })
  })
})

describe('totalDifferenceLabel', () => {
  const fmt = (n) => `$ ${n}`
  it('dice en palabras si sobra, falta o coincide', () => {
    expect(totalDifferenceLabel(29962, fmt)).toBe('En total sobran $ 29962')
    expect(totalDifferenceLabel(-7800, fmt)).toBe('En total faltan $ 7800')
    expect(totalDifferenceLabel(0, fmt)).toBe('En total, lo contado coincide con el sistema')
    expect(totalDifferenceLabel(null, fmt)).toBe(null)
  })
})

describe('cashStatusLabel', () => {
  it('describe el estado de la caja', () => {
    const fmt = () => '09:02'
    expect(cashStatusLabel({ open_session: { opened_at: '2026-10-13T12:02:00' } }, fmt, '2026-10-13')).toBe('Caja abierta · desde 09:02')
    expect(cashStatusLabel({ open_session: null }, fmt)).toBe('Caja cerrada')
    expect(cashStatusLabel(null, fmt)).toBe('Sin caja configurada')
  })
})

describe('apertura con hora anterior', () => {
  it('agrega el offset de Argentina a la hora del datetime-local', () => {
    expect(toArgentinaIso('2026-11-26T08:00')).toBe('2026-11-26T08:00:00-03:00')
    expect(toArgentinaIso('')).toBe(null)
  })
  it('lleva una hora UTC del backend al día de Argentina', () => {
    expect(argentinaDate('2026-11-27T02:30:00')).toBe('2026-11-26')
    expect(argentinaDate('2026-11-27T03:30:00')).toBe('2026-11-27')
  })
  it('dice si la caja se abrió un día anterior a hoy', () => {
    expect(openedBeforeToday({ opened_at: '2026-11-26T11:00:00' }, '2026-11-27')).toBe(true)
    expect(openedBeforeToday({ opened_at: '2026-11-27T11:00:00' }, '2026-11-27')).toBe(false)
  })
})

describe('argentinaLocalInput', () => {
  it('formatea un instante como valor de datetime-local en hora de Argentina', () => {
    expect(argentinaLocalInput(new Date('2026-11-27T14:05:00Z'))).toBe('2026-11-27T11:05')
  })
  it('lleva el valor a dd/mm HH:MM para el aviso', () => {
    expect(localInputLabel('2026-11-26T08:00')).toBe('26/11 08:00')
  })
})

describe('dateTimeLabel', () => {
  it('muestra la hora del backend en dd/mm HH:MM de Argentina', () => {
    expect(dateTimeLabel('2026-11-26T11:00:00')).toBe('26/11 08:00')
  })
})

describe('cashStatusLabel con apertura de otro día', () => {
  it('muestra la fecha si la caja se abrió antes de hoy', () => {
    const register = { open_session: { opened_at: '2026-11-26T11:00:00' } }
    expect(cashStatusLabel(register, undefined, '2026-11-27')).toBe('Caja abierta · desde 26/11 08:00')
  })
})
