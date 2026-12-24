// Medidas (en mm) de la hoja imprimible de gift cards: A4 con 8 tarjetas de 88 x 60 mm.
// Cada tarjeta lleva 3 mm de sangrado: el fondo pasa la línea de corte, así un corte apenas corrido no deja un
// filo blanco. Entre una tarjeta y otra queda un espacio en blanco (GAP), sin ninguna línea: las marcas de corte
// van solo en el margen de la hoja, afuera de todo el sangrado, y se van con el recorte.
export const PAGE = { width: 210, height: 297 }
export const CARD = { width: 88, height: 60 }
export const BLEED = 3
export const BAND = 10 // alto de la franja lima de abajo, como en las tarjetas impresas de Galia
export const GAP = 4 // espacio en blanco entre los sangrados de dos tarjetas
export const COLS = 2
export const ROWS = 4
export const PER_PAGE = COLS * ROWS

const MARK_GAP = 1 // separación entre el sangrado y el comienzo de la marca
const MARK_LENGTH = 5

const cellWidth = CARD.width + 2 * BLEED
const cellHeight = CARD.height + 2 * BLEED
const stepX = cellWidth + GAP
const stepY = cellHeight + GAP
const gridWidth = COLS * cellWidth + (COLS - 1) * GAP
const gridHeight = ROWS * cellHeight + (ROWS - 1) * GAP

// Márgenes iguales a izquierda y derecha: al dar vuelta la hoja por el lado largo, cada dorso cae detrás de su frente.
export const GRID = {
  left: (PAGE.width - gridWidth) / 2,
  top: (PAGE.height - gridHeight) / 2,
  width: gridWidth,
  height: gridHeight,
}

const round = (value) => Math.round(value * 100) / 100

// Caja de una celda (tarjeta + sangrado), con su posición en la hoja.
export function cellBox(index) {
  const col = index % COLS
  const row = Math.floor(index / COLS)
  return {
    left: round(GRID.left + col * stepX),
    top: round(GRID.top + row * stepY),
    width: cellWidth,
    height: cellHeight,
  }
}

// Posiciones de las líneas de corte: el borde real de cada tarjeta.
export function cutLines() {
  const xs = []
  for (let col = 0; col < COLS; col += 1) {
    const start = GRID.left + col * stepX + BLEED
    xs.push(round(start), round(start + CARD.width))
  }
  const ys = []
  for (let row = 0; row < ROWS; row += 1) {
    const start = GRID.top + row * stepY + BLEED
    ys.push(round(start), round(start + CARD.height))
  }
  return { xs, ys }
}

// Marcas de corte: trazos cortos en el margen, alineados con cada línea de corte. Nunca tocan una tarjeta.
export function cropMarks() {
  const { xs, ys } = cutLines()
  const top = GRID.top - MARK_GAP - MARK_LENGTH
  const bottom = GRID.top + GRID.height + MARK_GAP
  const left = GRID.left - MARK_GAP - MARK_LENGTH
  const right = GRID.left + GRID.width + MARK_GAP
  return [
    ...xs.flatMap((x) => [
      { x, y: round(top), width: 0, height: MARK_LENGTH },
      { x, y: round(bottom), width: 0, height: MARK_LENGTH },
    ]),
    ...ys.flatMap((y) => [
      { x: round(left), y, width: MARK_LENGTH, height: 0 },
      { x: round(right), y, width: MARK_LENGTH, height: 0 },
    ]),
  ]
}

// Solo para esta hoja: sin margen de página, porque las posiciones de arriba ya son sobre la hoja entera.
// Va después de PRINT_CSS (vouchers) y lo pisa; las dos hojas nunca se muestran a la vez.
export const GIFT_PRINT_CSS = `
@media print {
  @page { size: A4; margin: 0; }
}`
