import { describe, it, expect } from 'vitest'
import {
  homeItem,
  profileItem,
  employeeItems,
  navGroups,
  DEFAULT_GROUP,
  filterItems,
  filterGroups,
  matchesPath,
  getActiveGroup,
  getInitialGroup,
} from './navConfig'

describe('matchesPath', () => {
  it('no confunde prefijos sin barra', () => {
    expect(matchesPath('/payroll-claims', '/payroll')).toBe(false)
  })
  it('acepta subrutas', () => {
    expect(matchesPath('/payroll/7', '/payroll')).toBe(true)
  })
})

describe('getActiveGroup', () => {
  it.each([
    ['/products/modifiers', 'cocina'],
    ['/products/42', 'cocina'],
    ['/menu/inbox', 'clientes'],
    ['/cash-sessions/3', 'ventas'],
    ['/sales', 'ventas'],
    ['/expenses', 'gastos'],
    ['/schedules', 'equipo'],
    ['/payroll/7', 'equipo'],
    ['/payroll-claims', 'equipo'],
    ['/vacation-periods', 'equipo'],
  ])('%s → %s', (path, group) => {
    expect(getActiveGroup(path)).toBe(group)
  })

  it.each(['/dashboard', '/profile', '/my-schedule'])('%s → null', (path) => {
    expect(getActiveGroup(path)).toBeNull()
  })
})

describe('getInitialGroup', () => {
  it('sin grupo recordado abre el grupo por defecto', () => {
    expect(DEFAULT_GROUP).toBe('ventas')
    expect(getInitialGroup('/dashboard', null, navGroups)).toBe('ventas')
  })
  it('respeta el grupo recordado', () => {
    expect(getInitialGroup('/dashboard', 'cocina', navGroups)).toBe('cocina')
  })
  it('la ruta manda sobre el recordado', () => {
    expect(getInitialGroup('/stock', 'equipo', navGroups)).toBe('cocina')
  })
  it('sin grupos visibles no abre ninguno', () => {
    expect(getInitialGroup('/dashboard', 'ventas', [])).toBeNull()
  })
})

describe('filtros', () => {
  it('con permiso de Schedules ve Equipo y Configuración parcial', () => {
    const groups = filterGroups(navGroups, i => i.module === 'Schedules')
    expect(groups.map(g => g.id)).toEqual(['equipo', 'config'])
    expect(groups[0].items.map(i => i.label)).toEqual(['Grilla de horarios', 'Fichajes', 'Importar fichajes', 'Vacaciones de empleados'])
    expect(groups[1].items.map(i => i.label)).toEqual(['Horario del local', 'Feriados'])
  })
  it('sin permisos no hay grupos', () => {
    expect(filterGroups(navGroups, () => false)).toEqual([])
  })
  it('filterItems aplica canSee', () => {
    expect(filterItems(employeeItems, i => i.module === 'MyPayroll').map(i => i.label))
      .toEqual(['Mis sueldos', 'Mis documentos'])
  })
})

describe('estructura', () => {
  const allItems = [homeItem, profileItem, ...employeeItems, ...navGroups.flatMap(g => g.items)]

  it('orden de grupos por frecuencia', () => {
    expect(navGroups.map(g => g.id)).toEqual(['ventas', 'gastos', 'equipo', 'cocina', 'clientes', 'reportes', 'config'])
  })
  it('no repite íconos entre entradas', () => {
    expect(new Set(allItems.map(i => i.icon)).size).toBe(allItems.length)
  })
  it('no repite rutas', () => {
    expect(new Set(allItems.map(i => i.to)).size).toBe(allItems.length)
  })
  it('ningún grupo repite el nombre de una entrada, salvo Reportes', () => {
    const repeated = navGroups
      .filter(g => g.items.some(i => i.label === g.label))
      .map(g => g.id)
    expect(repeated).toEqual(['reportes'])
  })
})
