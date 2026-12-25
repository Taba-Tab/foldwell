/** Turns a plan into the list of paper pieces that stand on the sheet: rented things, poles, bulbs, trees, people, truck. */

import { STAGE_HEIGHT, TENTS, extent, placed, POLES, turned } from '@/plan/parts'
import type { Ground, Piece } from '@/plan/types'

import { heights } from './pieces/tent'

/** One paper piece. As long as its key stays the same, it is the same thing and does not fold down in between. */
export interface Standing {
  key: string
  code: string
  x: number
  z: number
  /** In radians */
  turn: number
  lift: number
  stretch?: number
  variant?: number
  tint?: [number, number, number]
  tent?: [width: number, length: number, edge: number, ridge: number]
  /** Rises a little later than its neighbors, in seconds */
  late?: number
}

export interface Lamp { x: number; y: number; z: number; power: number }
export interface Wire { key: string; from: [number, number, number]; to: [number, number, number] }

export interface Cast {
  standing: Standing[]
  lamps: Lamp[]
  wires: Wire[]
  tents: Standing[]
}

export interface Scenery {
  trees: boolean
  /** Which trees, one after the other: 1 cypress, 2 round tree, 3 palm */
  wood?: readonly number[]
  /** Guests and crew, or only the crew at work before the guests come */
  people: boolean | 'crew'
  truck: boolean
  ground: Ground
}

const RAD = Math.PI / 180
const SAG = 1.7
/** The same thing always gives the same number between 0 and 1, so people do not jump around. */
export function chance(text: string): number {
  let h = 2166136261
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619)
  h = Math.imul(h ^ (h >>> 15), 2246822507)
  h = Math.imul(h ^ (h >>> 13), 3266489909)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296
}

export function castOf(pieces: Piece[], scenery: Scenery): Cast {
  const cast: Cast = { standing: [], lamps: [], wires: [], tents: [] }
  if (!pieces.length) return cast
  for (const piece of pieces) {
    if (piece.kind === 'tent') tent(cast, piece, scenery.ground)
    else furniture(cast, piece)
  }
  const [left, back, right, front] = extent(pieces)
  if (scenery.truck) cast.standing.push(truckOf(pieces, left))
  if (scenery.trees) trees(cast, left, back, right, front, scenery.wood ?? [3, 2, 1, 2, 1, 2])
  if (scenery.people) people(cast, pieces, scenery.people === 'crew')
  highTables(cast, pieces)
  return cast
}

function furniture(cast: Cast, piece: Piece): void {
  const covered = piece.cloth.startsWith('cloth-')
  placed(piece).forEach((part, i) => {
    // A cloth reaches to the ground, so nobody would see the table below it.
    if (covered && part.code.startsWith('table-')) return
    if (part.code === 'string') return string(cast, piece, part, i)
    const tint: [number, number, number] | undefined = part.code === 'dance-panel' ? [Math.round(part.turn / 90) % 2, 0, 0] : undefined
    cast.standing.push({ key: `${piece.id}/${i}/${part.code}`, code: part.code, x: part.x, z: part.y, turn: (part.code === 'dance-panel' ? piece.turn : part.turn) * RAD, lift: part.lift, tint })
  })
  if (piece.kind === 'light-frame') {
    for (const side of [-1, 1]) {
      const [dx, dz] = turned((side * piece.cols) / 4, 0, piece.turn)
      cast.lamps.push({ x: piece.x + dx, y: 9.6, z: piece.y + dz, power: 0.95 })
    }
  }
}

/** High tables outside of a tent get one small light together, so nobody stands in the dark. */
function highTables(cast: Cast, pieces: Piece[]): void {
  const tables = pieces.filter((piece) => piece.kind === 'cocktail-table')
  const middle = (of: (piece: Piece) => number) => tables.reduce((sum, table) => sum + of(table), 0) / tables.length
  if (tables.length) cast.lamps.push({ x: middle((table) => table.x), y: 8.5, z: middle((table) => table.y) + 1.5, power: 0.72 })
}

/** Bulbs hang on a wire that sinks a little in the middle. */
function string(cast: Cast, piece: Piece, part: { x: number; y: number; turn: number; lift: number; length: number }, index: number): void {
  const [dx, dz] = turned(part.length, 0, part.turn)
  const at = (t: number): [number, number, number] => [part.x + dx * (t - 0.5), part.lift - 4 * SAG * t * (1 - t), part.y + dz * (t - 0.5)]
  const count = Math.max(4, Math.round(part.length / 2.3))
  for (let i = 0; i < count; i++) {
    cast.wires.push({ key: `${piece.id}/${index}/w${i}`, from: at(i / count), to: at((i + 1) / count) })
    if (!i) continue
    const [x, y, z] = at(i / count)
    cast.standing.push({ key: `${piece.id}/${index}/b${i}`, code: 'bulb', x, z, turn: 0, lift: y - 0.32, late: 0.25 + 0.2 * Math.abs(i / count - 0.5) })
  }
}

function tent(cast: Cast, piece: Piece, ground: Ground): void {
  const [width, length] = TENTS[piece.size]!
  const [edge, ridge] = heights(width)
  const put = (key: string, code: string, x: number, y: number, more: Partial<Standing> = {}) => {
    const [px, py] = turned(x, y, piece.turn)
    cast.standing.push({ key: `${piece.id}/${piece.size}/${key}`, code, x: piece.x + px, z: piece.y + py, turn: piece.turn * RAD, lift: 0, ...more })
  }
  const roof: Standing = {
    key: `${piece.id}/${piece.size}/roof`, code: `tent-${piece.size}`, x: piece.x, z: piece.y, turn: piece.turn * RAD, lift: 0, tent: [width, length, edge, ridge],
  }
  cast.standing.push(roof)
  cast.tents.push(roof)
  const hard = ground === 'asphalt' || ground === 'concrete'
  POLES[piece.size]!.forEach(([x, y], i) => {
    put(`pole${i}`, `pole-${width}`, x, y)
    // Ropes and stakes, or weights where no stake goes into the ground
    const [ox, oy] = [Math.sign(Math.round(x / (length / 2 - 0.1))), Math.sign(Math.round(y / (width / 2 - 0.1)))]
    if (!ox && !oy) return
    if (hard) put(`weight${i}`, 'weight', x + ox * 0.9, y + oy * 0.9)
    else put(`stake${i}`, 'stake', x + ox * 4, y + oy * 4)
  })
  const half = length / 2 - width / 2
  for (const x of half ? [-half, half] : [0]) put(`flag${x}`, 'flag', x, 0, { lift: ridge - 0.3, late: 0.45 })
  placed(piece).forEach((part, i) => {
    if (part.code.startsWith('tent-')) return
    if (part.code === 'side-wall') cast.standing.push({ key: `${piece.id}/${piece.size}/wall${i}`, code: 'side-wall', x: part.x, z: part.y, turn: part.turn * RAD, lift: 0, stretch: part.length, late: 0.25 })
    else cast.standing.push({ key: `${piece.id}/${piece.size}/${i}`, code: part.code, x: part.x, z: part.y, turn: part.turn * RAD, lift: part.code === 'lantern-set' ? edge + 2.6 : part.lift, late: 0.3 })
  })
  const count = Math.max(1, Math.round(length / 22))
  for (let i = 0; i < count; i++) {
    const [px, py] = turned(length * ((i + 0.5) / count - 0.5), 0, piece.turn)
    cast.lamps.push({ x: piece.x + px, y: edge + 2.2, z: piece.y + py, power: width === 20 ? 0.75 : 1 })
  }
}

// ---------------------------------------------------------------- everything that only shows the scale

/** The truck stops in front of the left part of the event, as close as the pieces there allow. */
function truckOf(pieces: Piece[], left: number): Standing {
  // At a small event it stops further to the left, so that it does not hide the buffet.
  const table = pieces.filter((piece) => piece.kind === 'buffet').map((piece) => extent([piece])[0])
  const x = table.length && Math.min(...table) < left + 35.5 ? Math.max(left - 14, Math.min(...table) - 20) : left + 24
  const near = pieces.map((piece) => extent([piece])).filter(([l, , r]) => l < x + 23 && r > x - 16)
  return { key: 'truck', code: 'truck', x, z: Math.max(...near.map(([, , , front]) => front)) + 11, turn: 6 * RAD, lift: 0, late: 0.1 }
}

/** Trees stand behind and beside the event, never in front of it. */
function trees(cast: Cast, left: number, back: number, right: number, front: number, wood: readonly number[]): void {
  const [wide, deep] = [right - left, front - back]
  const spots: [x: number, z: number][] = [
    [left + wide * 0.62, back - 11], [left + wide * 0.72, back - 6], [left + wide * 0.54, back - 8],
    [right + 9, back + deep * 0.05], [right + 15, back + deep * 0.3], [right + 11, back + deep * 0.5],
  ]
  spots.forEach(([x, z], i) => {
    cast.standing.push({ key: `tree${i}`, code: 'trees', x, z, turn: chance(`tree${i}`) * 6, lift: 0, variant: wood[i % wood.length], late: 0.1 + 0.04 * i })
  })
}

const CLOTHES = [5, 6, 7, 8, 5, 10, 9, 6]

/** One at a corner of the tent, two in front of it, and one on the side where the next piece is unfolded */
function crewAtWork(put: (key: string, x: number, z: number, variant: number, turn: number) => void, tent: Piece, inside: (dx: number, dy: number) => readonly [number, number]): void {
  const [width, length] = TENTS[tent.size]!
  const places = [[length * 0.2, width / 2 + 6, 0.5], [length * 0.2 + 3, width / 2 + 5, -0.6], [length / 2 + 5, width * 0.1, -0.4], [-length / 2 - 4, width * 0.18, 0.5]] as const
  places.forEach(([dx, dy, turn], i) => put(`crew/${tent.id}/${i}`, ...inside(dx, dy), 10, turn))
}

/** Small groups where people really stand: on the dance floor, at the bar, at high tables, beside the tent. */
function people(cast: Cast, pieces: Piece[], onlyCrew: boolean): void {
  const put = (key: string, x: number, z: number, variant: number, turn: number, scale = 1, lift = 0) => {
    const roll = (what: string) => chance(key + what)
    const tint: [number, number, number] = [Math.floor(roll('skin') * 5), CLOTHES[Math.floor(roll('clothes') * CLOTHES.length)]!, 11 + Math.floor(roll('hair') * 2.4)]
    cast.standing.push({ key: `person/${key}`, code: 'people', x, z, turn, lift, variant, tint, stretch: scale, late: 0.15 + roll('late') * 0.2 })
  }
  for (const piece of pieces) {
    const inside = (dx: number, dy: number) => {
      const [x, y] = turned(dx, dy, piece.turn)
      return [piece.x + x, piece.y + y] as const
    }
    if (onlyCrew) {
      if (piece.kind === 'tent') crewAtWork(put, piece, inside)
      continue
    }
    const dice = (what: string) => chance(piece.id + what)
    if (piece.kind === 'dance-floor') {
      const pairs = Math.min(5, Math.max(1, Math.round((piece.cols * piece.rows) / 9)))
      for (let i = 0; i < pairs; i++) {
        const a = (i / pairs) * 2 * Math.PI + dice('turn')
        const [x, z] = inside(Math.cos(a) * piece.cols * 1.15, Math.sin(a) * piece.rows * 1.05)
        put(`${piece.id}/${i}a`, x - 0.9, z + 0.2, 5 - (i % 3 === 2 ? 4 : 0), 0.35 + dice(`t${i}`) * 0.4)
        put(`${piece.id}/${i}b`, x + 0.95, z - 0.25, 6, -0.5 + dice(`s${i}`) * 0.5)
      }
      const [x, z] = inside(piece.cols * 1.25, piece.rows * 2 + 2.4)
      put(`${piece.id}/wheel`, x, z, 9, 0.25)
      put(`${piece.id}/child`, x + 3.1, z + 0.5, 8, -0.3)
    }
    if (piece.kind === 'stage') {
      const [x, z] = inside(-piece.cols * 0.9, piece.rows * 0.7)
      put(`${piece.id}/speaker`, x, z, 3, 0.5, 1, STAGE_HEIGHT)
    }
    if (piece.kind === 'bar') {
      const [x, z] = inside(1.6, 3.9)
      put(`${piece.id}/guest`, x, z, 2, 0.5)
      const [bx, bz] = inside(-1.2, -1.5)
      put(`${piece.id}/keeper`, bx, bz, 3, 0.2)
    }
    if (piece.kind === 'cocktail-table' && dice('people') < 0.62) {
      const [x, z] = inside(-1.95, 0.6)
      put(`${piece.id}/one`, x, z, dice('who') < 0.5 ? 1 : 3, 0.7)
      const [x2, z2] = inside(1.9, -0.5)
      put(`${piece.id}/two`, x2, z2, dice('other') < 0.5 ? 2 : 4, -0.5)
    }
    if (piece.kind === 'tent') {
      const [width, length] = TENTS[piece.size]!
      const [x, z] = inside(length / 2 + 4.5, width * 0.32)
      put(`${piece.id}/waiter`, x, z, 7, -0.3)
      const [x2, z2] = inside(length * 0.16, width / 2 + 5.6)
      put(`${piece.id}/guest`, x2, z2, 1, 0.3)
      put(`${piece.id}/guest2`, x2 + 2.1, z2 + 0.7, 2, -0.35)
    }
  }
  const truck = cast.standing.find((item) => item.code === 'truck')
  if (truck) {
    // In the evening work lamps hang above the truck, at its back and beside the cab.
    cast.lamps.push({ x: truck.x + 8, y: 18, z: truck.z + 5, power: 0.6 }, { x: truck.x + 14, y: 8, z: truck.z + 8, power: 0.42 }, { x: truck.x - 8, y: 9, z: truck.z + 8, power: 0.42 })
    put('crew1', truck.x + 21.5, truck.z + 3.2, 10, 0.5)
    put('crew2', truck.x - 14.6, truck.z + 3.4, 10, 0.2)
  }
  // Our people always wear tomato.
  for (const item of cast.standing) if (item.key.startsWith('person/crew')) item.tint = [item.tint![0], 5, 11]
}
