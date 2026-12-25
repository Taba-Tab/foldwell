/** How every rental item stands in its picture: the piece alone, and beside it the same piece at work. Everything in feet, z points to the front. */

import type { Block } from '../src/paper/camera.ts'
import type { Lamp, Standing } from '../src/paper/cast.ts'
import type { Piece, SentPiece } from '../src/plan/types.ts'

/** From, to and the text of a measuring line on the sheet */
type Line = [x1: number, z1: number, x2: number, z2: number, text: string]

interface Draft {
  pieces: SentPiece[]
  also?: Standing[]
  measures?: Line[]
  lamps?: Lamp[]
  /** Room for something that the camera would not find by itself */
  room?: Block[]
  /** The part of the picture that the piece may fill */
  box?: [x: number, y: number, w: number, h: number]
  /** Size of lines and numbers. 1 is the size for a whole event. */
  fine?: number
  /** Feet between two lines of the grid */
  square?: number
  roof?: number
  turn?: number
  tilt?: number
  people?: boolean
}

export interface Scene extends Draft {
  tall: Record<string, number>
  blocks: Block[]
}

const DEGREE = Math.PI / 180
let count = 0
const id = () => `p${count++}`
const one = (size: string, x = 0, y = 0, turn = 0): SentPiece => ({ id: id(), kind: 'single', size, x, y, turn })
const piece = (kind: Piece['kind'], x: number, y: number, more: Partial<Piece> = {}): SentPiece => ({ id: id(), kind, x, y, ...more })
const thing = (code: string, x: number, z: number, turn = 0, more: Partial<Standing> = {}): Standing => ({ key: `also/${id()}`, code, x, z, turn: turn * DEGREE, lift: 0, ...more })
const person = (x: number, z: number, variant: number, turn: number, tint: [skin: number, clothes: number, hair: number], lift = 0) =>
  thing('people', x, z, turn, { variant, tint, stretch: 1, lift })
const ring = (code: string, seats: number, r: number, x: number, z: number) =>
  Array.from({ length: seats }, (_, i) => {
    const angle = ((i + 0.5) / seats) * 2 * Math.PI
    return thing(code, x + Math.cos(angle) * r, z + Math.sin(angle) * r, angle / DEGREE - 90)
  })

const HIGH: Record<string, number> = {
  'round-table': 3.2, 'long-table': 3.2, 'cocktail-table': 3.8, 'chair-stack': 5.9, 'dance-floor': 0.2, stage: 9.4, bar: 4.2, buffet: 4.2, dj: 5, 'light-frame': 11.6,
  heater: 7.7, umbrella: 8.8, fan: 6.2, 'light-post': 11.8, 'shade-sail': 11, 'stage-deck': 1, 'stage-steps': 1, 'access-ramp': 3.6, 'dance-panel': 0.2,
  uplight: 0.7, 'power-box': 1, generator: 3.4, 'drink-tub': 2.2, sofa: 2.8, armchair: 2.8, 'table-coffee': 1.6,
}

/** The camera shows everything that stands in the scene, and the numbers on the ground. */
function scene(draft: Draft): Scene {
  const fine = draft.fine ?? 1
  const tall = Object.fromEntries(draft.pieces.filter(({ kind }) => kind !== 'tent').map((item) => [item.id, HIGH[item.size === 'umbrella' ? 'umbrella' : item.kind] ?? HIGH[item.size!] ?? 3.1]))
  const lines = (draft.measures ?? []).map(([x1, z1, x2, z2]): Block =>
    z1 === z2 ? { left: x1, right: x2, back: z1, front: z1 + 3.6 * fine, top: 0 } : { left: x1 - 3.4 * fine, right: x1, back: z1, front: z2, top: 0 })
  const others = (draft.also ?? []).map(({ code, x, z, lift }): Block =>
    code === 'people' ? { left: x - 0.8, right: x + 0.8, back: z - 0.5, front: z + 0.5, top: lift + 5.9 } : { left: x - 0.9, right: x + 0.9, back: z - 0.9, front: z + 0.9, top: 3.1 })
  return { ...draft, tall, blocks: [...lines, ...others, ...(draft.room ?? [])] }
}

const LINEN = { cloth: 'cloth-round-120', chair: 'chair-chiavari' }

/** A tent with tables at comfortable distances. A tent of 20 ft has room for two rows only when they stand closer. */
export function tablesIn(size: string): [x: number, y: number][] {
  const [width, length] = size.split('x').map(Number) as [number, number]
  const places = (room: number) => {
    const n = Math.floor((room - 10) / (width === 20 ? 10 : 12)) + 1
    const step = Math.min(13, (room - 10) / Math.max(1, n - 1))
    return Array.from({ length: n }, (_, i) => (i - (n - 1) / 2) * step)
  }
  return places(length).flatMap((x) => places(width).map((y): [number, number] => [x, y]))
}

function tent(size: string): Scene {
  const [width, length] = size.split('x').map(Number) as [number, number]
  const made = scene({
    pieces: [piece('tent', 0, 0, { size }), ...tablesIn(size).map(([x, y]) => piece('round-table', x, y, { seats: 8, ...LINEN }))],
    also: [person(length / 2 + 3.4, width / 2 + 0.4, 1, 25, [2, 6, 11]), person(length / 2 + 5.4, width / 2 - 0.4, 2, -30, [0, 5, 12])],
    roof: 0.6, fine: width === 20 ? 0.8 : 1, box: [0.03, 0.05, 0.94, 0.9],
  })
  made.blocks.push({ left: -length / 2 - 5.6, right: length / 2, back: -width / 2, front: width / 2 + 5.6, top: 0 })
  return made
}

/** Two chairs from two sides, and ten of them on a stack, as they come from the truck. */
const chairs = (code: string, wide: string) => scene({
  pieces: [one(code, 0, 0.6, 205), one(code, 3, -0.7, 325), piece('chair-stack', 5.6, -1.9, { seats: 10, chair: code, turn: 200 })],
  measures: [[-0.75, 2.3, 0.75, 2.3, wide]], fine: 0.19, square: 1, tilt: 24,
})

const LONG = { seats: 8, cloth: 'cloth-long-8' }

export const SCENES: Record<string, Scene> = {
  ...Object.fromEntries(['20x20', '20x30', '20x40', '30x30', '30x45', '30x60', '40x40', '40x60', '40x80'].map((size) => [`tent-${size}`, tent(size)])),
  'side-wall': scene({ pieces: [piece('tent', 0, 0, { size: '20x30', walls: 4 }), piece('long-table', -6, 0, { ...LONG, chair: 'chair-resin' }), piece('long-table', 6, 0, { ...LONG, chair: 'chair-resin' })], also: [person(19, 5, 1, 25, [3, 9, 11])], roof: 0.72, fine: 0.8, tilt: 28 }),
  'table-round-60': scene({ pieces: [one('table-round-60'), piece('round-table', 8.6, -4.2, { seats: 8, ...LINEN })], measures: [[-2.5, 3.5, 2.5, 3.5, '60 in']], fine: 0.26, square: 1, tilt: 27 }),
  'table-round-48': scene({ pieces: [one('table-round-48')], also: [...ring('chair-resin', 6, 3, 7, -3.2), thing('table-round-48', 7, -3.2)], measures: [[-2, 3, 2, 3, '48 in']], fine: 0.22, square: 1, tilt: 27 }),
  'table-long-8': scene({ pieces: [one('table-long-8'), piece('long-table', 6.4, -7, { ...LONG, chair: 'chair-resin' })], measures: [[-4, 2.5, 4, 2.5, '8 ft']], fine: 0.28, square: 1, tilt: 27 }),
  'table-long-6': scene({ pieces: [one('table-long-6'), piece('dj', 6.4, -5.6)], measures: [[-3, 2.4, 3, 2.4, '6 ft']], fine: 0.25, square: 1, tilt: 27 }),
  'table-cocktail': scene({ pieces: [one('table-cocktail'), piece('cocktail-table', 5.6, -2.2, { cloth: 'cloth-cocktail', seats: 6 })], also: [person(3.6, -1.5, 1, 40, [1, 8, 12]), person(7.6, -2.6, 4, -30, [3, 5, 11])], measures: [[-1.25, 2.1, 1.25, 2.1, '30 in']], fine: 0.18, square: 1, tilt: 22 }),
  'chair-resin': chairs('chair-resin', '17 in'),
  'chair-chiavari': chairs('chair-chiavari', '16 in'),
  'chair-folding': chairs('chair-folding', '18 in'),
  'stool-bar': scene({ pieces: [one('stool-bar', 0, 0.8, 190), one('stool-bar', 2.7, 0.2, 230), piece('bar', 5, -3.4, { cols: 1 })], measures: [[-0.65, 2, 0.65, 2, '16 in']], fine: 0.15, square: 1, tilt: 24 }),
  sofa: scene({ pieces: [one('sofa', 0, 0, 180), one('table-coffee', 0.6, 3.6, 0), one('armchair', 6.2, 1.6, 250)], measures: [[-3, 5.6, 3, 5.6, '72 in']], fine: 0.22, square: 1, tilt: 30 }),
  armchair: scene({ pieces: [one('armchair', 0, 0, 165), one('armchair', 4.6, -1, 215)], measures: [[-1.5, 2.4, 1.5, 2.4, '36 in']], fine: 0.17, square: 1, tilt: 27 }),
  'table-coffee': scene({ pieces: [one('table-coffee', 0, 0), one('sofa', 1.4, -4.4, 180)], measures: [[-1.75, 1.7, 1.75, 1.7, '42 in']], fine: 0.17, square: 1, tilt: 30 }),
  'cloth-round-120': scene({ pieces: [piece('round-table', 0, 0, { cloth: 'cloth-round-120' }), piece('round-table', 8.8, -4.2, { seats: 8, ...LINEN })], measures: [[-2.8, 3.9, 2.8, 3.9, '60 in']], fine: 0.26, square: 1, tilt: 27 }),
  'cloth-long-8': scene({ pieces: [piece('long-table', 0, 0, { cloth: 'cloth-long-8' }), piece('long-table', 6.4, -7, { ...LONG, chair: 'chair-chiavari' })], measures: [[-4, 2.5, 4, 2.5, '8 ft']], fine: 0.28, square: 1, tilt: 27 }),
  'cloth-cocktail': scene({ pieces: [piece('cocktail-table', 0, 0, { cloth: 'cloth-cocktail', seats: 0 }), piece('cocktail-table', 4, -1.8, { cloth: 'cloth-cocktail', seats: 0 }), one('table-cocktail', 8, -3.6)], measures: [[-1.25, 2, 1.25, 2, '30 in']], fine: 0.18, square: 1, tilt: 24 }),
  runner: scene({ pieces: [piece('long-table', 0, 0, { cloth: 'cloth-long-8' }), piece('long-table', 6.4, -7, { ...LONG, chair: 'chair-chiavari' })], also: [thing('runner', 0, 0), thing('runner', 6.4, -7)], measures: [[-4, 2.5, 4, 2.5, '8 ft']], fine: 0.28, square: 1, tilt: 30 }),
  'napkin-set': scene({ pieces: [piece('round-table', 0, 0, { seats: 8, ...LINEN })], fine: 0.16, square: 1, tilt: 40 }),
  'dance-panel': scene({ pieces: [piece('dance-floor', 7.6, -3.6, { cols: 3, rows: 3 }), one('dance-panel', -2.6, 1.6)], also: [person(6.4, -3.6, 5, 25, [2, 6, 11]), person(8.4, -3.9, 6, -30, [1, 5, 12])], measures: [[-4.6, 4.4, -0.6, 4.4, '4 ft']], fine: 0.26, square: 1, tilt: 29 }),
  'stage-deck': scene({ pieces: [one('stage-deck', 0, 0), one('stage-deck', 9, -4.6), one('stage-deck', 9, -8.6)], also: [person(10, -6.4, 2, 10, [3, 8, 11], 1)], measures: [[-4, 3, 4, 3, '8 ft']], fine: 0.28, square: 1, tilt: 27 }),
  'stage-steps': scene({ pieces: [one('stage-steps', 0, 1.6), one('stage-deck', 1.8, -1.6), one('stage-deck', 1.8, -5.6)], also: [person(3.4, -2, 1, 20, [0, 10, 12], 1)], measures: [[-1.5, 3.4, 1.5, 3.4, '3 ft']], fine: 0.2, square: 1, tilt: 25 }),
  'stage-backdrop': scene({ pieces: [piece('stage', 0, 0, { cols: 2, rows: 2, walls: 2 })], also: [person(-2.4, 0.8, 2, 10, [2, 7, 11], 1), person(1.4, 0.4, 4, -15, [4, 8, 11], 1)], measures: [[-8, 5.4, 0, 5.4, '8 ft']], fine: 0.32, square: 1, tilt: 21 }),
  'access-ramp': scene({ pieces: [one('access-ramp', -3.2, 3, 0), one('stage-deck', 0.4, -5, 0), one('stage-deck', 0.4, -9, 0)], also: [person(-3.2, 10.6, 9, 200, [1, 7, 11])], measures: [[-5.6, -3, -5.6, 9, '12 ft']], fine: 0.3, square: 1, tilt: 30 }),
  'string-50': scene({ pieces: [piece('light-frame', 0, 0, { cols: 24, rows: 16 }), piece('dance-floor', 0, 0, { cols: 5, rows: 3 })], people: true, fine: 0.55, square: 5, tilt: 21 }),
  'light-post': scene({ pieces: [one('light-post', 0, 0), piece('light-frame', 13, -7, { cols: 16, rows: 9 })], also: [person(3, 0.8, 3, 20, [1, 5, 11])], fine: 0.36, square: 1, tilt: 17 }),
  'lantern-set': scene({ pieces: [piece('tent', 0, 0, { size: '20x30', lanterns: 3 }), piece('long-table', -6, 0, { ...LONG, chair: 'chair-chiavari' }), piece('long-table', 6, 0, { ...LONG, chair: 'chair-chiavari' })], also: [person(19, 5, 2, 25, [3, 9, 11])], roof: 0.42, fine: 0.8, tilt: 24 }),
  uplight: scene({ pieces: [one('uplight', -2.6, 0), one('uplight', 2.6, 0)], also: [thing('side-wall', 0, -1.6, 0, { stretch: 9 }), person(5.6, 0.6, 4, -20, [2, 6, 11])], room: [{ left: -5, right: 5, back: -1.7, front: -1.5, top: 8 }], measures: [[-2.95, 1.1, -2.25, 1.1, '8 in']], lamps: [{ x: -2.6, y: 1.8, z: -0.6, power: 0.7 }, { x: 2.6, y: 1.8, z: -0.6, power: 0.7 }], fine: 0.2, square: 1, tilt: 17 }),
  'power-box': scene({ pieces: [one('power-box', 0, 0), piece('dj', 5.2, -3.4)], measures: [[-0.75, 1.3, 0.75, 1.3, '18 in']], fine: 0.17, square: 1, tilt: 25 }),
  generator: scene({ pieces: [one('generator', 0, 0)], also: [person(-4.2, 0.4, 10, 30, [3, 5, 11])], measures: [[-2.5, 2.4, 2.5, 2.4, '5 ft']], fine: 0.19, square: 1, tilt: 24 }),
  'bar-counter': scene({ pieces: [piece('bar', 0, 0, { cols: 2, chair: 'stool-bar' })], people: true, also: [thing('drink-tub', 7.4, -1.4)], measures: [[-6, 4.6, 0, 4.6, '6 ft']], fine: 0.26, square: 1, tilt: 25 }),
  'buffet-counter': scene({ pieces: [piece('buffet', 0, 0, { cols: 2 })], also: [person(-2.4, 2.9, 2, 190, [2, 9, 11]), person(5, 2.7, 4, 170, [0, 6, 12])], measures: [[-8, 3.4, 0, 3.4, '8 ft']], fine: 0.29, square: 1, tilt: 27 }),
  'chafing-dish': scene({ pieces: [piece('buffet', 0, 0, { cols: 1 })], fine: 0.17, square: 1, tilt: 31 }),
  'drink-tub': scene({ pieces: [one('drink-tub', 0, 0.6), one('drink-tub', 2.9, -0.4), piece('bar', 4.6, -4.8, { cols: 1 })], measures: [[-1.1, 2, 1.1, 2, '26 in']], fine: 0.17, square: 1, tilt: 27 }),
  heater: scene({ pieces: [one('heater', 0, 0), piece('cocktail-table', 5, -1.4, { cloth: 'cloth-cocktail', seats: 6 })], also: [person(3.1, -0.6, 1, 40, [2, 5, 11]), person(7, -1.8, 3, -35, [0, 6, 12])], lamps: [{ x: 0, y: 6.4, z: 0.4, power: 0.5 }, { x: 5, y: 7, z: 2, power: 0.4 }], measures: [[-1, 1.7, 1, 1.7, '24 in']], fine: 0.22, square: 1, tilt: 18 }),
  umbrella: scene({ pieces: [piece('cocktail-table', 0, 0, { size: 'umbrella' }), piece('cocktail-table', 9.6, -4.2, { size: 'umbrella' })], also: [person(-1.9, 1.4, 4, 40, [1, 8, 12]), person(2.2, 1, 2, -40, [3, 7, 11])], measures: [[-4.5, 4.4, 4.5, 4.4, '9 ft']], fine: 0.34, square: 1, tilt: 20 }),
  fan: scene({ pieces: [one('fan', 0, 0, 200)], also: [person(3.6, -0.6, 3, -20, [3, 8, 11])], measures: [[-1.2, 1.8, 1.2, 1.8, '30 in']], fine: 0.19, square: 1, tilt: 20 }),
  'shade-sail': scene({ pieces: [one('shade-sail', 0, 0), piece('buffet', 0, -0.6, { cols: 1 })], also: [person(-1.8, 2.4, 4, 170, [2, 6, 11]), person(2.4, 2.8, 2, 200, [0, 5, 12])], measures: [[-6, 7.4, 6, 7.4, '12 ft']], fine: 0.36, square: 1, tilt: 24 }),
}

const crew = (x: number, z: number, skin: number, turn: number) => person(x, z, 10, turn, [skin, 5, 11])

/** The family portrait: pieces from all eight groups, the tall ones at the back, and everybody to the same scale. */
export const PORTRAIT: Scene = scene({
  pieces: [
    piece('tent', -27, -47, { size: '40x60' }), piece('tent', 25, -42, { size: '30x30' }), piece('tent', 56, -37, { size: '20x20' }),
    piece('stage', -47, -14, { cols: 2, rows: 2, walls: 2 }), piece('bar', -27, -13, { cols: 2, chair: 'stool-bar' }), piece('buffet', -8, -13, { cols: 2 }),
    piece('light-frame', 16, -14, { cols: 20, rows: 12 }), piece('dance-floor', 16, -14, { cols: 4, rows: 2 }),
    piece('cocktail-table', 35, -13, { size: 'umbrella' }), one('generator', 44.5, -11),
    piece('chair-stack', -53, 1, { seats: 10, chair: 'chair-resin', turn: 200 }), piece('chair-stack', -49, 1, { seats: 10, chair: 'chair-chiavari', turn: 200 }), piece('chair-stack', -45, 1, { seats: 10, chair: 'chair-folding', turn: 200 }),
    piece('long-table', -34, 1, { ...LONG, chair: 'chair-resin' }), piece('round-table', -20, 1, { seats: 8, ...LINEN }), piece('cocktail-table', -10.6, 1, { cloth: 'cloth-cocktail' }),
    one('sofa', -1, 1, 180), one('armchair', 5.6, 1.6, 215), one('heater', 11, 1), one('fan', 16.4, 1, 180), one('drink-tub', 21, 2), one('table-coffee', 26.6, 2), one('power-box', 31, 2.4), one('uplight', 34, 2.4), one('uplight', 36, 2.4),
  ],
  also: [{ ...thing('truck', 60, 1, 4), key: 'truck' }, crew(39.6, 4.4, 1, 20), crew(42, 3.8, 3, 0), crew(-14.4, 4.6, 0, 15), crew(-56.4, 2.6, 4, 25)],
  measures: [], roof: 1, turn: -9, tilt: 25,
})
