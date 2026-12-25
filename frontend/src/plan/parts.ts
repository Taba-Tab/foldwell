/**
 * What a piece consists of, with exact places. This is the same calculation as backend/app/domain/planning/pieces.py.
 *
 * The browser needs it to draw at once while somebody moves a table. A test compares both sides with parts-cases.json,
 * so they cannot drift apart. Prices and stock never use this file.
 */

import shared from './symbols.json'
import type { Piece } from './types'

export interface Part {
  code: string
  x: number
  y: number
  turn: number
  lift: number
  length: number
}

export type Shape = [name: 'line' | 'rect' | 'circle' | 'path', look: 'main' | 'thin' | 'dash' | 'fill', ...numbers: number[]]

export const TENTS = shared.tents as unknown as Record<string, [width: number, length: number]>
export const POLES = shared.poles as unknown as Record<string, [number, number][]>
export const SYMBOLS = shared.symbols as unknown as Record<string, Shape[]>
export const KIND_NAMES = shared.kinds as Record<string, string>

export const TABLE_HEIGHT = 2.5
export const STAGE_HEIGHT = 1
export const CHAIRS_PER_STACK = 10

const part = (code: string, x = 0, y = 0, turn = 0, lift = 0, length = 0): Part => ({ code, x, y, turn, lift, length })
const degrees = (radians: number) => (radians * 180) / Math.PI
const up = (value: number) => Math.ceil(value - 1e-9)

export function turned(x: number, y: number, by: number): [number, number] {
  const a = (by * Math.PI) / 180
  return [x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a)]
}

export const evenly = (count: number, length: number) => Array.from({ length: count }, (_, i) => length * ((i + 0.5) / count - 0.5))

const grid = (cols: number, rows: number) => Array.from({ length: cols * rows }, (_, n) => [n % cols, Math.floor(n / cols)] as const)

function roundSeats(count: number, open: number): Part[] {
  return Array.from({ length: count }, (_, i) => {
    const angle = Math.PI / 2 + (Math.floor((i + 1) / 2) * (i % 2 ? 1 : -1) * 2 * Math.PI) / count
    const r = i < open ? 3 : 3.45
    return part(i < open ? 'wheelchair-place' : 'chair', Math.cos(angle) * r, Math.sin(angle) * r, degrees(angle) - 90)
  })
}

const LONG_SEATS = [[-3, 1], [3, 1], [-3, -1], [3, -1], [-1, 1], [1, 1], [-1, -1], [1, -1]] as const

const longSeats = (count: number, open: number) =>
  LONG_SEATS.slice(0, count).map(([x, side], i) => part(i < open ? 'wheelchair-place' : 'chair', x, side * (i < open ? 1.9 : 2.15), side > 0 ? 0 : 180))

function blockSeats(p: Piece): Part[] {
  return Array.from({ length: p.seats }, (_, i) => {
    const row = Math.floor(i / p.cols)
    const col = i % p.cols
    const open = col === 0 && row % 2 === 0 && row / 2 < p.open
    return part(open ? 'wheelchair-place' : 'chair', 1 + col * 2 - p.cols, 1.5 + row * 3 - p.rows * 1.5)
  })
}

export function strands(width: number, depth: number): Part[] {
  const w = width / 2
  const d = depth / 2
  const lines = [[-w, -d, w, -d], [w, -d, w, d], [w, d, -w, d], [-w, d, -w, -d], [-w, -d, w, d], [w, -d, -w, d]] as const
  return lines.map(([x1, y1, x2, y2]) => part('string', (x1 + x2) / 2, (y1 + y2) / 2, degrees(Math.atan2(y2 - y1, x2 - x1)), 11, Math.hypot(x2 - x1, y2 - y1)))
}

function tentSides(size: string): [length: number, x: number, y: number, turn: number][] {
  const [width, length] = TENTS[size]!
  return [[length, 0, -width / 2, 0], [width, -length / 2, 0, 90], [width, length / 2, 0, 90], [length, 0, width / 2, 0]]
}

function wallPlaces(size: string, sections: number): Part[] {
  const places = tentSides(size).flatMap(([length, x, y, turn]) => {
    const count = up(length / 20)
    return evenly(count, length).map((along) => part('side-wall', x + (turn ? 0 : along), y + (turn ? along : 0), turn, 0, length / count))
  })
  return places.slice(0, sections)
}

function tent(p: Piece): Part[] {
  const [width, length] = TENTS[p.size]!
  const lanterns = evenly(p.lanterns, length).map((x) => part('lantern-set', x, 0, 0, 9))
  const uplights = [-1, 1].flatMap((side) => evenly(up(p.uplights / 2), length).map((x) => part('uplight', x, side * (width / 2 - 0.8))))
  return [part(`tent-${p.size}`), ...wallPlaces(p.size, p.walls), ...lanterns, ...uplights.slice(0, p.uplights)]
}

function stage(p: Piece): Part[] {
  const decks = grid(p.cols, p.rows).map(([i, j]) => part('stage-deck', 8 * i + 4 - 4 * p.cols, 4 * j + 2 - 2 * p.rows))
  const backdrop = Array.from({ length: p.walls }, (_, i) => part('stage-backdrop', 8 * i + 4 - 4 * p.walls, 0.3 - 2 * p.rows, 0, STAGE_HEIGHT))
  const ramp = p.open ? [part('access-ramp', 4 * p.cols + 1.5, 6 - 2 * p.rows)] : []
  return [...decks, part('stage-steps', -4 * p.cols - 1, 2 * p.rows - 1.5, 90), ...ramp, ...backdrop, part('power-box', 4 * p.cols - 1.5, -2 * p.rows - 0.6)]
}

function bar(p: Piece): Part[] {
  const middles = Array.from({ length: p.cols }, (_, i) => 6 * i + 3 - 3 * p.cols)
  const stools = p.chair ? evenly(p.cols * 3, p.cols * 6).map((x) => part('stool-bar', x, 2.6)) : []
  return [...middles.map((x) => part('bar-counter', x, 0.5)), ...middles.map((x) => part('drink-tub', x, -2.6)), ...stools]
}

function buffet(p: Piece): Part[] {
  const middles = Array.from({ length: p.cols }, (_, i) => 8 * i + 4 - 4 * p.cols)
  return [...middles.map((x) => part('buffet-counter', x)), ...middles.flatMap((x) => [-2.5, 0, 2.5].map((dx) => part('chafing-dish', x + dx, 0, 0, TABLE_HEIGHT + 0.5)))]
}

function lightFrame(p: Piece): Part[] {
  const w = p.cols / 2
  const d = p.rows / 2
  const corners = [[-w, -d], [w, -d], [w, d], [-w, d]] as const
  return [...corners.map(([x, y]) => part('light-post', x, y)), ...strands(p.cols, p.rows)]
}

function chairStack(p: Piece): Part[] {
  const stacks = up(p.seats / CHAIRS_PER_STACK)
  return Array.from({ length: p.seats }, (_, i) =>
    part('chair', 2 * Math.floor(i / CHAIRS_PER_STACK) + 1 - stacks, 0, 0, 0.32 * (i % CHAIRS_PER_STACK)))
}

/** All rental items and marks of a piece, around its middle and not turned yet. */
export function parts(p: Piece): Part[] {
  const cloth = p.cloth ? [part(p.cloth)] : []
  const withChairs = (things: Part[], seats: Part[]) => [...things, ...seats.map((seat) => (seat.code === 'chair' ? { ...seat, code: p.chair } : seat))]
  switch (p.kind) {
    case 'tent': return tent(p)
    case 'round-table':
      return withChairs([part('table-round-60'), ...cloth, ...(p.cloth ? [part('napkin-set', 0, 0, 0, TABLE_HEIGHT)] : [])], roundSeats(p.seats, p.open))
    case 'long-table': return withChairs([part('table-long-8'), ...cloth], longSeats(p.seats, p.open))
    case 'cocktail-table': return [part('table-cocktail'), ...cloth, ...(p.size === 'umbrella' ? [part('umbrella')] : [])]
    case 'chair-block': return withChairs([], blockSeats(p))
    case 'dance-floor': return grid(p.cols, p.rows).map(([i, j]) => part('dance-panel', 4 * i + 2 - 2 * p.cols, 4 * j + 2 - 2 * p.rows, 90 * ((i + j) % 2)))
    case 'stage': return stage(p)
    case 'bar': return bar(p)
    case 'buffet': return buffet(p)
    case 'dj': return [part('table-long-6', 0, 1), part('cloth-long-8', 0, 1), part('dj-gear', 0, 1, 0, TABLE_HEIGHT), part('power-box', 2.6, -2)]
    case 'lounge': return [part('sofa', 0, -3, 180), part('armchair', -4.6, 1.2, 90), part('armchair', 4.6, 1.2, 270), part('table-coffee', 0, 1)]
    case 'light-frame': return lightFrame(p)
    case 'chair-stack': return withChairs([], chairStack(p))
    case 'single': return [part(p.size)]
  }
}

/** All parts with their places on the sheet. */
export function placed(piece: Piece): Part[] {
  return parts(piece).map((item) => {
    const [x, y] = turned(item.x, item.y, piece.turn)
    return { ...item, x: piece.x + x, y: piece.y + y, turn: item.turn + piece.turn }
  })
}

/** Tents, light frames and shade sails stand above other pieces. */
export const isCover = (piece: Piece) => piece.kind === 'tent' || piece.kind === 'light-frame' || piece.size === 'shade-sail'

/** Width, depth and height of an item that is drawn as a plain box, for example "box:8x4x3" */
export function boxSize(code: string): [width: number, depth: number, height: number] {
  const [w, d, h] = code.startsWith('box:') ? code.slice(4).split('x').map(Number) : []
  return [w || 2, d || 2, h || 2]
}

/** The drawing of a part. Items that the owner has added are drawn like one of ours, or as a box with their real size. */
export function symbol(code: string): Shape[] {
  const known = SYMBOLS[code]
  if (known) return known
  const [w, d] = boxSize(code)
  return [['rect', 'main', 0, 0, w, d, 0], ['line', 'thin', -w / 2, -d / 2, w / 2, d / 2]]
}

/** Left, top, right and bottom of a symbol */
export function reach(code: string): [left: number, top: number, right: number, bottom: number] {
  const corners = symbol(code).map(([name, , ...v]) => {
    const [x, y, w, d] = v as [number, number, number, number]
    if (name === 'rect') return [x - w / 2, y - d / 2, x + w / 2, y + d / 2] as const
    if (name === 'circle') return [x - w, y - w, x + w, y + w] as const
    const [across, down] = [v.filter((_, i) => i % 2 === 0), v.filter((_, i) => i % 2 === 1)]
    return [Math.min(...across), Math.min(...down), Math.max(...across), Math.max(...down)] as const
  })
  if (!corners.length) return [-1, -1, 1, 1]
  return [Math.min(...corners.map((c) => c[0])), Math.min(...corners.map((c) => c[1])), Math.max(...corners.map((c) => c[2])), Math.max(...corners.map((c) => c[3]))]
}

/** The rectangle around a piece that is not turned. Used for selecting, measuring and for the camera. */
export function footprint(p: Piece): [width: number, depth: number] {
  switch (p.kind) {
    case 'tent': return [TENTS[p.size]![1], TENTS[p.size]![0]]
    case 'round-table': return [8.8, 8.8]
    case 'long-table': return [8, 6]
    case 'cocktail-table': return p.seats ? [5.2, 5.2] : [2.5, 2.5]
    case 'chair-block': return [p.cols * 2, p.rows * 3]
    case 'dance-floor': return [p.cols * 4, p.rows * 4]
    case 'stage': return [p.cols * 8 + (p.open ? 6.4 : 4.2), Math.max(p.rows * 4 + 2.2, p.open ? 24 - 4 * p.rows : 0)]
    case 'bar': return [p.cols * 6, 7]
    case 'buffet': return [p.cols * 8, 3]
    case 'dj': return [8, 6]
    case 'lounge': return [12.4, 9]
    case 'light-frame': return [p.cols, p.rows]
    case 'chair-stack': return [2 * Math.max(1, up(p.seats / CHAIRS_PER_STACK)), 2]
    case 'single': {
      const [left, top, right, bottom] = reach(p.size)
      return [2 * Math.max(-left, right), 2 * Math.max(-top, bottom)]
    }
  }
}

/** Left, top, right and bottom of a piece on the sheet. */
export function bounds(p: Piece): [number, number, number, number] {
  const [w, d] = footprint(p)
  const a = (p.turn * Math.PI) / 180
  const hw = (Math.abs(Math.cos(a)) * w + Math.abs(Math.sin(a)) * d) / 2
  const hd = (Math.abs(Math.sin(a)) * w + Math.abs(Math.cos(a)) * d) / 2
  return [p.x - hw, p.y - hd, p.x + hw, p.y + hd]
}

export function extent(pieces: Piece[]): [number, number, number, number] {
  if (!pieces.length) return [-20, -15, 20, 15]
  const all = pieces.map(bounds)
  return [Math.min(...all.map((b) => b[0])), Math.min(...all.map((b) => b[1])), Math.max(...all.map((b) => b[2])), Math.max(...all.map((b) => b[3]))]
}
