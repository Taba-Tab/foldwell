/** What can be put on the sheet, how it is called, and what can be changed about it. */

import { bounds, isCover, TENTS } from '@/plan/parts'
import { type Piece, complete } from '@/plan/types'

export interface CatalogItem {
  id: number; code: string; slug: string; name: string; price: string; setup_price: string; setup_included: boolean; size: string; width: string; depth: string; model: string
}
export interface CatalogGroup { code: string; slug: string; name: string; items: CatalogItem[] }

type Shape = Partial<Piece> & Pick<Piece, 'kind'>
export interface Kit { name: string; shape: Shape }

const size = (piece: Piece) => `${piece.cols * 4} by ${piece.rows * 4} ft`

/** The same names as in backend/app/domain/planning/words.py */
export function pieceName(piece: Piece, items: Map<string, CatalogItem>): string {
  switch (piece.kind) {
    case 'tent': return `Tent ${TENTS[piece.size]?.join(' by ')} ft`
    case 'round-table': return `Round table, ${piece.seats} places`
    case 'long-table': return `Long table, ${piece.seats} places`
    case 'cocktail-table': return piece.size === 'umbrella' ? 'High table with umbrella' : 'High table'
    case 'chair-block': return `Rows of chairs, ${piece.seats} places`
    case 'dance-floor': return `Dance floor ${size(piece)}`
    case 'stage': return `Stage ${piece.cols * 8} by ${piece.rows * 4} ft`
    case 'bar': return `Bar, ${piece.cols * 6} ft`
    case 'buffet': return `Buffet, ${piece.cols * 8} ft`
    case 'dj': return 'DJ table'
    case 'lounge': return 'Sofa corner'
    case 'light-frame': return `Light strings over ${piece.cols} by ${piece.rows} ft`
    case 'chair-stack': return `Spare chairs, ${piece.seats}`
    case 'single': return items.get(piece.size)?.name ?? piece.size.replaceAll('-', ' ').replace(/^./, (first) => first.toUpperCase())
  }
}

/** New tables look like the ones that are already on the plan. */
export function kitsFor(pieces: Piece[], items: Map<string, CatalogItem>): { name: string; kits: Kit[] }[] {
  const table = pieces.find((piece) => piece.kind === 'round-table' || piece.kind === 'long-table')
  const chair = pieces.find((piece) => piece.chair)?.chair || 'chair-resin'
  const cloth = !table || table.cloth !== ''
  const block: Shape = { kind: 'chair-block', seats: 40, cols: 10, rows: 4, chair }
  const single = (code: string): Kit[] => (items.has(code) ? [{ name: items.get(code)!.name, shape: { kind: 'single', size: code } }] : [])
  const known = new Set(['heater', 'umbrella', 'fan', 'shade-sail', 'generator', 'power-box', 'uplight', 'light-post', 'drink-tub', 'access-ramp', 'table-round-48', 'table-long-6'])
  // Items that the owner has added have no kit of their own, so they come as single pieces.
  const others = [...items.values()].filter((item) => !SPECIAL.has(item.code) && !known.has(item.code))
  return [
    {
      name: 'Tables and seats',
      kits: [
        { name: 'Round table with 8 chairs', shape: { kind: 'round-table', seats: 8, chair, cloth: cloth ? 'cloth-round-120' : '' } },
        { name: 'Long table with 8 chairs', shape: { kind: 'long-table', seats: 8, chair, cloth: cloth ? 'cloth-long-8' : '' } },
        { name: 'High table', shape: { kind: 'cocktail-table', cloth: cloth ? 'cloth-cocktail' : '' } },
        { name: '40 chairs in rows', shape: block },
        { name: 'Sofa corner', shape: { kind: 'lounge' } },
        { name: '20 spare chairs', shape: { kind: 'chair-stack', seats: 20, chair } },
        ...single('table-round-48'), ...single('table-long-6'),
      ],
    },
    {
      name: 'Food, music, dancing',
      kits: [
        { name: 'Buffet, 16 ft', shape: { kind: 'buffet', cols: 2 } },
        { name: 'Bar, 12 ft', shape: { kind: 'bar', cols: 2 } },
        { name: 'Dance floor, 16 by 16 ft', shape: { kind: 'dance-floor', cols: 4, rows: 4 } },
        { name: 'DJ table', shape: { kind: 'dj' } },
        { name: 'Stage, 16 by 8 ft', shape: { kind: 'stage', cols: 2, rows: 2, walls: 2 } },
      ],
    },
    { name: 'Light, power, weather', kits: [{ name: 'Light strings, 20 by 20 ft', shape: { kind: 'light-frame', cols: 20, rows: 20 } }, ...[...known].slice(0, 8).flatMap(single)] },
    { name: 'Tents', kits: Object.entries(TENTS).map(([code, [w, l]]) => ({ name: `Tent ${w} by ${l} ft`, shape: { kind: 'tent', size: code } })) },
    ...(others.length ? [{ name: 'More from our catalog', kits: others.flatMap((item) => single(item.code)) }] : []),
  ]
}

/** Items that always come as a part of a piece, or that lie on a table. */
const SPECIAL = new Set([
  ...Object.keys(TENTS).map((code) => `tent-${code}`), 'side-wall', 'table-round-60', 'table-long-8', 'table-cocktail', 'chair-resin', 'chair-chiavari', 'chair-folding', 'stool-bar', 'sofa',
  'armchair', 'table-coffee', 'cloth-round-120', 'cloth-long-8', 'cloth-cocktail', 'runner', 'napkin-set', 'dance-panel', 'stage-deck', 'stage-steps', 'stage-backdrop', 'string-50',
  'lantern-set', 'bar-counter', 'buffet-counter', 'chafing-dish',
])

// -------------------------------------------------------------- what can be changed

type NumberField = 'seats' | 'open' | 'cols' | 'rows' | 'walls' | 'lanterns' | 'uplights'
export type Knob =
  | { kind: 'number'; field: NumberField; label: string; least: number; most: number; step?: number; unit?: (value: number) => string }
  | { kind: 'choice'; field: 'chair' | 'cloth' | 'size'; label: string; options: [value: string, name: string][] }

const CHAIRS: [string, string][] = [['chair-resin', 'White resin'], ['chair-chiavari', 'Wooden chiavari'], ['chair-folding', 'Folding']]
const feet = (each: number) => (value: number) => `${value * each} ft`

export function knobsOf(piece: Piece): Knob[] {
  const chairs: Knob = { kind: 'choice', field: 'chair', label: 'Chairs', options: CHAIRS }
  const wheel: Knob = { kind: 'number', field: 'open', label: 'Wheelchair places', least: 0, most: Math.min(piece.seats, 2) }
  switch (piece.kind) {
    case 'tent': return [
      { kind: 'choice', field: 'size', label: 'Size', options: Object.entries(TENTS).map(([code, [w, l]]) => [code, `${w} by ${l} ft`]) },
      { kind: 'number', field: 'walls', label: 'Side walls', least: 0, most: wallsOf(piece.size) },
      { kind: 'number', field: 'lanterns', label: 'Sets of lanterns', least: 0, most: 4 },
      { kind: 'number', field: 'uplights', label: 'Uplights', least: 0, most: 24, step: 2 },
    ]
    case 'round-table': return [{ kind: 'number', field: 'seats', label: 'Places', least: 1, most: 10 }, wheel, chairs, { kind: 'choice', field: 'cloth', label: 'Cloth', options: [['cloth-round-120', 'Long cloth'], ['', 'No cloth']] }]
    case 'long-table': return [
      { kind: 'number', field: 'seats', label: 'Places', least: 1, most: 8 }, wheel, chairs,
      { kind: 'choice', field: 'cloth', label: 'Cloth', options: [['cloth-long-8', 'Long cloth'], ['runner', 'Linen runner'], ['', 'No cloth']] },
    ]
    case 'cocktail-table': return [
      { kind: 'choice', field: 'cloth', label: 'Cover', options: [['cloth-cocktail', 'Stretch cover'], ['', 'No cover']] },
      { kind: 'choice', field: 'size', label: 'Umbrella', options: [['', 'Without'], ['umbrella', 'With umbrella']] },
    ]
    case 'chair-block': return [
      { kind: 'number', field: 'cols', label: 'Chairs in a row', least: 2, most: 30 }, { kind: 'number', field: 'rows', label: 'Rows', least: 1, most: 40 },
      { ...wheel, most: Math.ceil(piece.rows / 2) }, chairs,
    ]
    case 'dance-floor': return [{ kind: 'number', field: 'cols', label: 'Width', least: 1, most: 15, unit: feet(4) }, { kind: 'number', field: 'rows', label: 'Depth', least: 1, most: 15, unit: feet(4) }]
    case 'stage': return [
      { kind: 'number', field: 'cols', label: 'Width', least: 1, most: 6, unit: feet(8) }, { kind: 'number', field: 'rows', label: 'Depth', least: 1, most: 6, unit: feet(4) },
      { kind: 'number', field: 'walls', label: 'Backdrops', least: 0, most: piece.cols }, { kind: 'number', field: 'open', label: 'Access ramp', least: 0, most: 1 },
    ]
    case 'bar': return [{ kind: 'number', field: 'cols', label: 'Length', least: 1, most: 8, unit: feet(6) }, { kind: 'choice', field: 'chair', label: 'Bar stools', options: [['', 'Without'], ['stool-bar', 'With stools']] }]
    case 'buffet': return [{ kind: 'number', field: 'cols', label: 'Length', least: 1, most: 8, unit: feet(8) }]
    case 'light-frame': return [
      { kind: 'number', field: 'cols', label: 'Width', least: 8, most: 60, step: 4, unit: feet(1) }, { kind: 'number', field: 'rows', label: 'Depth', least: 8, most: 60, step: 4, unit: feet(1) },
    ]
    case 'chair-stack': return [{ kind: 'number', field: 'seats', label: 'Chairs', least: 5, most: 60, step: 5 }, chairs]
    default: return []
  }
}

const wallsOf = (code: string) => (TENTS[code] ?? [20, 20]).reduce((sum, side) => sum + 2 * Math.ceil(side / 20), 0)

/** Sets one value and keeps the others possible. */
export function adjust(piece: Piece, field: Knob['field'], value: string | number): Piece {
  const next = { ...piece, [field]: value }
  if (next.kind === 'chair-block') next.seats = next.cols * next.rows
  if (next.kind === 'stage') next.walls = Math.min(next.walls, next.cols)
  if (next.kind === 'tent') next.walls = Math.min(next.walls, wallsOf(next.size))
  if (next.kind !== 'stage') next.open = Math.min(next.open, next.kind === 'chair-block' ? Math.ceil(next.rows / 2) : next.seats)
  return next
}

// -------------------------------------------------------------- new pieces

const NAMES: Partial<Record<Piece['kind'], string>> = {
  'round-table': 'table', 'long-table': 'table', 'cocktail-table': 'high', 'chair-block': 'chairs', 'dance-floor': 'floor', 'light-frame': 'light', 'chair-stack': 'spare',
}

export function newId(kind: Piece['kind'], pieces: Piece[]): string {
  const name = NAMES[kind] ?? kind
  const used = new Set(pieces.map((piece) => piece.id))
  let number = 1
  while (used.has(`${name}-new-${number}`)) number++
  return `${name}-new-${number}`
}

/** The free place that is nearest to a point. The server checks the plan afterwards and says when a way is too narrow. */
export function freePlace(piece: Piece, pieces: Piece[], x: number, y: number): Piece {
  const others = pieces.filter((other) => (piece.kind === 'tent' ? true : !isCover(other)) && other.id !== piece.id).map(bounds)
  const room = piece.kind === 'tent' ? 12 : isCover(piece) ? -100 : 2
  const fits = (candidate: Piece) => {
    const [l, t, r, b] = bounds(candidate)
    return !others.some((other) => l - room < other[2] && r + room > other[0] && t - room < other[3] && b + room > other[1])
  }
  for (let distance = 0; distance <= 160; distance += 2) {
    const steps = Math.max(1, Math.round(distance / 2) * 4)
    for (let i = 0; i < steps; i++) {
      const angle = (2 * Math.PI * i) / steps
      const candidate = { ...piece, x: Math.round(x + Math.cos(angle) * distance), y: Math.round(y + Math.sin(angle) * distance) }
      if (fits(candidate)) return candidate
    }
  }
  return { ...piece, x: Math.round(x), y: Math.round(y) }
}

export const makePiece = (shape: Shape, pieces: Piece[]): Piece => complete({ x: 0, y: 0, ...shape, id: newId(shape.kind, pieces) })
