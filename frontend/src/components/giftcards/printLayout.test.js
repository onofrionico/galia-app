import { describe, expect, it } from 'vitest'
import { BAND, BLEED, CARD, GAP, GIFT_PRINT_CSS, GRID, PAGE, PER_PAGE, cellBox, cropMarks, cutLines } from './printLayout'

describe('hoja de gift cards', () => {
  it('entran 8 tarjetas con sangrado en un A4, centradas', () => {
    expect(PER_PAGE).toBe(8)
    expect(GRID.left).toBeGreaterThan(BLEED * 2)
    expect(GRID.left * 2 + GRID.width).toBeCloseTo(PAGE.width)
    expect(GRID.top * 2 + GRID.height).toBeCloseTo(PAGE.height)
  })

  it('el fondo de cada tarjeta pasa la línea de corte por el sangrado', () => {
    const box = cellBox(0)
    const { xs, ys } = cutLines()
    expect(xs[0] - box.left).toBe(BLEED)
    expect(ys[0] - box.top).toBe(BLEED)
    expect(xs[1] - xs[0]).toBe(CARD.width)
    expect(ys[1] - ys[0]).toBe(CARD.height)
  })

  it('entre los sangrados de dos tarjetas queda un espacio en blanco', () => {
    expect(GAP).toBeGreaterThan(0)
    expect(cellBox(1).left).toBeCloseTo(cellBox(0).left + cellBox(0).width + GAP)
    expect(cellBox(2).top).toBeCloseTo(cellBox(0).top + cellBox(0).height + GAP)
  })

  it('ninguna marca de corte toca una tarjeta ni su sangrado', () => {
    const right = GRID.left + GRID.width
    const bottom = GRID.top + GRID.height
    for (const mark of cropMarks()) {
      const outsideX = mark.x + mark.width <= GRID.left || mark.x >= right
      const outsideY = mark.y + mark.height <= GRID.top || mark.y >= bottom
      expect(outsideX || outsideY).toBe(true)
      expect(mark.x).toBeGreaterThanOrEqual(0)
      expect(mark.y).toBeGreaterThanOrEqual(0)
      expect(mark.x + mark.width).toBeLessThanOrEqual(PAGE.width)
      expect(mark.y + mark.height).toBeLessThanOrEqual(PAGE.height)
    }
  })

  it('hay una marca arriba y abajo por cada corte vertical, y a cada lado por cada corte horizontal', () => {
    const { xs, ys } = cutLines()
    expect(cropMarks()).toHaveLength(xs.length * 2 + ys.length * 2)
  })

  it('la franja lima de abajo entra en la tarjeta y deja lugar al contenido', () => {
    expect(BAND).toBeGreaterThan(0)
    expect(BAND).toBeLessThan(CARD.height / 4)
  })

  it('la hoja se imprime sin margen de página', () => {
    expect(GIFT_PRINT_CSS).toContain('margin: 0')
  })
})
