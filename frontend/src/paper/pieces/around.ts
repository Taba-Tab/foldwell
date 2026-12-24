/** Everything that is not rented and only shows the scale: trees, people and our truck. */

import { type Cut, type Flat, type Point, Tone, arc, block, circle, mirrored } from '../cut'

const HALF = Math.PI / 2

/** A flat shape that stands on the ground and is turned around the middle of the tree. */
const standing = (turn: number) => (u: number, v: number): Point => [Math.cos(turn) * u, v, Math.sin(turn) * u]
const across = (turn: number, thick = 0.14): Point => [-Math.sin(turn) * thick, 0, Math.cos(turn) * thick]

/** Three cards, slotted into each other. */
function slotted(cut: Cut, outline: Flat[], cards = 3): void {
  for (let i = 0; i < cards; i++) cut.card(outline, standing((i * Math.PI) / cards), across((i * Math.PI) / cards))
}

export function cypress(cut: Cut): void {
  cut.variant = 1
  cut.with({ tone: Tone.leaf }, () => slotted(cut, mirrored([[0, 19], [0.9, 15.6], [0.6, 15.4], [1.7, 11.4], [1.2, 11.1], [2.4, 6.6], [1.8, 6.3], [2.7, 2.2], [0.5, 1.9], [0.5, 0]])))
}

export function roundTree(cut: Cut): void {
  cut.variant = 2
  cut.with({ tone: Tone.kraft }, () => slotted(cut, mirrored([[0.35, 5.2], [0.35, 1], [0.75, 0]]), 2))
  // Six round cards in one slot, like the paper balls that hang over a party
  cut.with({ tone: Tone.leaf }, () => slotted(cut, circle(16, 3.8).map(([u, v]) => [u * 0.97, v * 1.06 + 8.1] as const), 6))
}

/** Every frond is a long leaf with a fold in the middle and two bends. */
export function palm(cut: Cut): void {
  cut.variant = 3
  const h = 19
  cut.with({ tone: Tone.kraft }, () => slotted(cut, mirrored([[0.32, h], [0.42, 12], [0.55, 6], [0.95, 0]]), 2))
  cut.with({ tone: Tone.leaf }, () => {
    for (let i = 0; i < 11; i++) {
      const a = (i / 11) * 2 * Math.PI + 0.2
      const drop = i % 2 ? 1 : 0.55
      const at = (r: number, side: number, y: number): Point => [Math.cos(a) * r - Math.sin(a) * side, h + y, Math.sin(a) * r + Math.cos(a) * side]
      const line = [[0, 0.05, 0.1], [2.2, 1.0, 1.35 * (1.3 - drop * 0.5)], [4.6, 0.95, 0.5 - drop * 0.6], [6.4, 0.05, -1.2 - drop * 1.9]] as const
      for (let s = 0; s < 3; s++) {
        const [r0, w0, y0] = line[s]!
        const [r1, w1, y1] = line[s + 1]!
        for (const side of [-1, 1]) cut.quad(at(r0, 0, y0), at(r1, 0, y1), at(r1, side * w1, y1 - 0.42 * w1), at(r0, side * w0, y0 - 0.42 * w0))
      }
    }
    cut.with({ tone: Tone.butter, lean: 0 }, () => cut.rings(6, { r: 0.55, y: h - 0.8 }, { r: 0.3, y: h + 0.3 }))
  })
}

// ---------------------------------------------------------------- people

const HEAD: Flat[] = circle(9, 0.42, 0.35).map(([u, v]) => [u * 0.9, v + 5.35] as const)

/** A person is three layers of paper: arms and legs behind, clothes, head. A tab on the ground keeps them upright. */
function person(cut: Cut, variant: number, clothes: Flat[], behind: Flat[][], hair: Flat[] | null, extra?: () => void): void {
  cut.variant = variant
  const plane = (z: number) => (u: number, v: number): Point => [u, v, z]
  cut.with({ tone: Tone.skin }, () => {
    for (const shape of behind) cut.card(shape, plane(-0.1), [0, 0, 0.1])
    cut.card(HEAD, plane(0.02), [0, 0, 0.12])
    cut.card(block(0, 4.7, 0.26, 0.4), plane(0), [0, 0, 0.1])
  })
  cut.with({ tone: Tone.clothes }, () => cut.card(clothes, plane(0.02), [0, 0, 0.16]))
  if (hair) cut.with({ tone: Tone.hair }, () => cut.card(hair, plane(-0.08), [0, 0, 0.18]))
  extra?.()
  cut.with({ tone: Tone.shade, lean: 0 }, () => cut.box(1.3, 0.06, 1.1))
}

const LEGS = [block(-0.28, 0, 0.26, 2.6), block(0.28, 0, 0.26, 2.6)]
const armsDown: Flat[][] = [[[-0.62, 4.5], [-0.42, 4.55], [-0.72, 2.5], [-0.95, 2.6]], [[0.42, 4.55], [0.62, 4.5], [0.95, 2.6], [0.72, 2.5]]]
const armsUp: Flat[][] = [[[-0.4, 4.6], [-0.55, 4.25], [-1.6, 5.7], [-1.42, 5.85]], [[0.55, 4.25], [0.4, 4.6], [1.05, 6.35], [1.27, 6.25]]]
const DRESS = mirrored([[0.2, 4.75], [0.55, 4.55], [0.38, 3.5], [1.25, 1.0], [0.8, 0.85], [0.4, 1.0]])
const SUIT = mirrored([[0.2, 4.8], [0.66, 4.55], [0.62, 2.55], [0.58, 0.12], [0.1, 0.12], [0.06, 2.35]])
const SHIRT = mirrored([[0.2, 4.8], [0.7, 4.5], [0.62, 2.35]])
const SKIRT = mirrored([[0.4, 3.35], [0.85, 1.55]])
const BUN: Flat[] = [...arc(0, 5.42, 0.46, 0.5, -10, 190, 7), [-0.3, 5.5], [0.3, 5.5]]
const LONG_HAIR: Flat[] = [...arc(0, 5.42, 0.5, 0.48, 0, 180, 7), [-0.56, 4.5], [-0.3, 4.45], [-0.3, 5.45], [0.3, 5.45], [0.3, 4.45], [0.56, 4.5]]

/** Ten figures. Numbers 5 and 6 dance, 7 carries a tray, 8 is a child, 9 sits in a wheelchair, 10 belongs to our crew. */
export function people(cut: Cut): void {
  person(cut, 1, DRESS, [...armsDown, ...LEGS], LONG_HAIR)
  person(cut, 2, SUIT, armsDown, BUN)
  person(cut, 3, SHIRT, [...armsDown, ...LEGS], BUN, () => cut.with({ tone: Tone.ink }, () => cut.card(mirrored([[0.6, 2.5], [0.56, 0.1], [0.12, 0.1], [0.06, 2.1]]), (u, v) => [u, v, 0], [0, 0, 0.1])))
  person(cut, 4, SHIRT, [...armsDown, ...LEGS], LONG_HAIR, () => cut.with({ tone: Tone.kraft }, () => cut.card(SKIRT, (u, v) => [u, v, 0.06], [0, 0, 0.16])))
  person(cut, 5, DRESS, [...armsUp, ...LEGS], LONG_HAIR)
  person(cut, 6, SUIT, armsUp, BUN)
  const tray: Flat[][] = [armsDown[0]!, [[0.4, 4.6], [0.5, 4.2], [1.5, 4.75], [1.42, 4.95]]]
  person(cut, 7, SHIRT, [...tray, ...LEGS], BUN, () => {
    cut.with({ tone: Tone.ink }, () => cut.card(mirrored([[0.6, 2.5], [0.56, 0.1], [0.12, 0.1], [0.06, 2.1]]), (u, v) => [u, v, 0], [0, 0, 0.1]))
    cut.with({ tone: Tone.kraft }, () => cut.plate(10, 0.75, 5, 0.1, [1.5, 0.1]))
    cut.with({ tone: Tone.leaf }, () => { for (const x of [1.2, 1.5, 1.8]) cut.rings(5, { r: 0.08, y: 5.1 }, { r: 0.13, y: 5.5 }, 0, [x, 0.1]) })
  })
  child(cut)
  wheelchair(cut)
  person(cut, 10, SHIRT, [...armsDown, ...LEGS], BUN, () => {
    cut.with({ tone: Tone.ink }, () => cut.card(mirrored([[0.62, 2.5], [0.58, 0.1], [0.1, 0.1], [0.05, 2.1]]), (u, v) => [u, v, 0], [0, 0, 0.12]))
    // Cap
    cut.with({ tone: Tone.tomato }, () => cut.card([...arc(0, 5.5, 0.47, 0.42, 0, 180, 6), [0.75, 5.45], [0.75, 5.56]], (u, v) => [u, v, 0.04], [0, 0, 0.18]))
  })
}

function child(cut: Cut): void {
  cut.variant = 8
  const s = 0.64
  const small = (z: number) => (u: number, v: number): Point => [u * s * 1.12, v * s, z]
  cut.with({ tone: Tone.skin }, () => {
    for (const shape of [...armsUp.slice(0, 1), armsDown[1]!, ...LEGS]) cut.card(shape, small(-0.08), [0, 0, 0.1])
    cut.card(HEAD.map(([u, v]) => [u * 1.25, (v - 5.35) * 1.25 + 5.4] as const), small(0.02), [0, 0, 0.12])
  })
  cut.with({ tone: Tone.clothes }, () => cut.card(mirrored([[0.2, 4.75], [0.62, 4.5], [0.9, 1.9]]), small(0.02), [0, 0, 0.15]))
  cut.with({ tone: Tone.hair }, () => cut.card(BUN.map(([u, v]) => [u * 1.25, (v - 5.35) * 1.25 + 5.4] as const), small(-0.08), [0, 0, 0.17]))
  cut.with({ tone: Tone.shade, lean: 0 }, () => cut.box(1, 0.06, 0.9))
}

/** Seen from the side: a large wheel as a cut ring, the person sits upright and looks to the right. */
function wheelchair(cut: Cut): void {
  cut.variant = 9
  const plane = (z: number) => (u: number, v: number): Point => [u, v, z]
  cut.with({ tone: Tone.skin }, () => {
    cut.card(HEAD.map(([u, v]) => [u, v - 1.25] as const), plane(0), [0, 0, 0.14])
    cut.card([[0.9, 1.75], [1.2, 1.75], [1.35, 0.35], [1.75, 0.3], [1.75, 0.12], [1.12, 0.12]], plane(0), [0, 0, 0.12])
  })
  cut.with({ tone: Tone.clothes }, () => cut.card([[-0.35, 3.55], [0.3, 3.55], [0.42, 2.2], [1.25, 2.1], [1.25, 1.6], [-0.42, 1.55]], plane(0.02), [0, 0, 0.2]))
  cut.with({ tone: Tone.hair }, () => cut.card(BUN.map(([u, v]) => [u, v - 1.25] as const), plane(-0.06), [0, 0, 0.18]))
  cut.with({ tone: Tone.ink }, () => {
    const ring = (r: number): Flat[] => circle(16, r).map(([u, v]) => [u - 0.1, v + 1.05] as const)
    for (const z of [-0.55, 0.55]) cut.card(ring(1.05), plane(z), [0, 0, 0.1], [ring(0.86)])
    cut.card([[-0.75, 3.2], [-0.6, 3.2], [-0.5, 1.6], [1.2, 1.6], [1.2, 1.45], [-0.62, 1.45]], plane(-0.4), [0, 0, 0.9])
    cut.card(circle(8, 0.3).map(([u, v]) => [u + 1.05, v + 0.3] as const), plane(0.45), [0, 0, 0.1])
  })
  cut.with({ tone: Tone.shade, lean: 0 }, () => cut.box(2.6, 0.05, 1.6))
}

// ---------------------------------------------------------------- truck

/** Our truck looks to the left. Its rear door is open, and the ramp lies on the ground. */
export function truck(cut: Cut): void {
  const deep = 7.6
  const half = deep / 2
  const side = (outline: Flat[], out = deep, holes: Flat[][] = []) => cut.card(outline, (u, v) => [u, v, -half], [0, 0, out], holes)
  const arch = (x: number, r = 1.75): Flat[] => arc(x, 1.5, r, r, 180, 0, 8)
  // Driver's cab: one outline with a sloping windshield and the arch for the wheel
  cut.with({ tone: Tone.tomato }, () => side([[-12, 1.3], ...arch(-9.3), [-5.3, 1.3], [-5.3, 8.3], [-8.6, 8.3], [-10.6, 5.2], [-12, 4.7]].reverse() as Flat[]))
  cut.with({ tone: Tone.glass }, () => {
    for (const z of [half + 0.03, -half - 0.03]) cut.face([[-10.15, 5.25], [-8.5, 7.75], [-6.5, 7.75], [-6.5, 5.25]], [], (u, v) => [u, v, z])
    cut.quad([-10.66, 5.32, half - 0.5], [-8.76, 8.12, half - 0.5], [-8.76, 8.12, -half + 0.5], [-10.66, 5.32, -half + 0.5])
  })
  // Door, handle, light and bumper
  cut.with({ tone: Tone.ink }, () => {
    for (const x of [-10.35, -6.2]) cut.quad([x, 2.2, half + 0.03], [x + 0.09, 2.2, half + 0.03], [x + 0.09, 8, half + 0.03], [x, 8, half + 0.03])
    cut.box(0.75, 0.16, 0.12, [-6.95, 4.4, half + 0.04])
    cut.box(0.5, 0.62, deep + 0.3, [-12.1, 1.15, 0])
    cut.box(0.34, 1.2, 0.5, [-10.5, 5.6, half + 0.45])
  })
  cut.with({ tone: Tone.butter }, () => { for (const z of [-2.7, 2.7]) cut.box(0.16, 0.75, 1.1, [-12.05, 2.6, z]) })
  // Box body: walls, roof and floor from single panels, open at the back
  const [front, rear, low, high] = [-4.9, 11.6, 2.5, 11.6]
  const walls = [half + 0.2, -half - 0.2]
  walls.forEach((z, i) => {
    cut.card(block((front + rear) / 2, low, rear - front, high - low), (u, v) => [u, v, z], [0, 0, i ? 0.2 : -0.2])
  })
  cut.box(rear - front + 0.3, 0.22, deep + 0.7, [(front + rear) / 2, high, 0])
  cut.box(0.2, high - low, deep + 0.4, [front, low, 0])
  cut.with({ tone: Tone.shade }, () => cut.box(rear - front, 0.25, deep, [(front + rear) / 2, low - 0.25, 0], true))
  // Two stripes on the long side, folded around the edge
  cut.with({ tone: Tone.butter }, () => {
    for (const [y, h] of [[3.15, 0.95], [4.35, 0.3]] as const) cut.quad([front, y, half + 0.23], [rear, y, half + 0.23], [rear, y + h, half + 0.23], [front, y + h, half + 0.23])
  })
  // What we bring: rolled roof, boxes and a stack of chairs, visible through the open door
  cut.with({ tone: Tone.kraft }, () => { cut.box(3, 3.4, 3, [9.2, low, -1.8]); cut.box(2.4, 2.2, 2.6, [9.4, low, 1.8]) })
  cut.with({ tone: Tone.butter }, () => cut.box(2.6, 1.6, 2.6, [9.2, low + 3.4, -1.8]))
  // Ramp with cross bars
  cut.quad([rear, low, -1.9], [rear, low, 1.9], [rear + 7.6, 0.08, 1.9], [rear + 7.6, 0.08, -1.9])
  cut.with({ tone: Tone.shade }, () => {
    for (let i = 1; i < 7; i++) {
      const t = i / 7
      const y = low + (0.08 - low) * t
      cut.box(0.12, 0.1, 3.6, [rear + 7.6 * t, y, 0])
    }
    for (const z of [-1.9, 1.9]) cut.triangle([rear, 0, z], [rear, low, z], [rear + 7.6, 0.02, z])
  })
  // Rear doors, folded open against the sides
  for (const z of [-1, 1]) cut.quad([rear + 0.1, low, z * (half + 0.2)], [rear + 2.6, low, z * (half + 2.6)], [rear + 2.6, high, z * (half + 2.6)], [rear + 0.1, high, z * (half + 0.2)])
  // Wheels: a thick ring and a bright hub
  for (const x of [-9.3, 5.6, 8.6]) {
    for (const z of [half - 0.95, -half + 0.05]) {
      cut.with({ tone: Tone.ink }, () => cut.card(circle(18, 1.5).map(([u, v]) => [u + x, v + 1.5] as const), (u, v) => [u, v, z], [0, 0, 0.9]))
      cut.with({ tone: Tone.shade }, () => cut.face(circle(10, 0.7).map(([u, v]) => [u + x, v + 1.5] as const), [], (u, v) => [u, v, z > 0 ? z + 0.94 : z - 0.04]))
    }
  }
}
export const TRUCK_NAME = { x: 3.35, y: 7.4, z: 4.06, width: 12.6 }
export const QUARTER = HALF
