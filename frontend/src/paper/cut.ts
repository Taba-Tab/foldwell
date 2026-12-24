/**
 * Cuts and folds paper. Every piece of the model is built here from flat panels, in real feet, y pointing up.
 *
 * A panel can hang on a fold (a flap). While a piece stands up, one value goes from 0 to 1: the whole piece rises from the
 * sheet, and its flaps turn around their folds. The movement itself happens in the shader, see shaders.ts.
 */

import { BufferAttribute, InstancedBufferGeometry, ShapeUtils, Vector2 } from 'three'

export type Point = readonly [x: number, y: number, z: number]
export type Flat = readonly [u: number, v: number]

/** Colors are slots of a palette, so day and evening can use other values. See light.ts. */
export const Tone = {
  paper: 0, butter: 1, tomato: 2, ink: 3, leaf: 4, kraft: 5, sky: 6, glass: 7, skin: 8, clothes: 9, hair: 10, lantern: 11, bulb: 12, wood: 13, shade: 14, turned: 15,
} as const
export type ToneSlot = (typeof Tone)[keyof typeof Tone]

/** A fold around a level line through `at`. `along` is the direction of this line on the ground, `angle` how far it is turned while folded. */
export interface Flap {
  at: Point
  along: number
  angle: number
  /** From which part of the movement on it opens, 0 to 1. */
  start?: number
}

const NO_FLAP: Flap = { at: [0, 0, 0], along: 0, angle: 0 }
/** Thickness of the paper in feet. At the size of the cover this is about one pixel. */
export const THICK = 0.13

export class Cut {
  private readonly places: number[] = []
  private readonly quads: number[] = []
  private readonly flapsAt: number[] = []
  private readonly flapsBy: number[] = []
  private readonly tones: number[] = []
  tone: ToneSlot = Tone.paper
  /** 1: falls backwards when it is folded flat, like a card in a pop-up book. 0: sinks down, while its flaps spread out. */
  lean = 1
  /** Several shapes can share one geometry. Each instance shows only the shape with its own number. */
  variant = 0
  flap: Flap = NO_FLAP

  with(change: Partial<Pick<Cut, 'tone' | 'lean' | 'flap'>>, work: () => void): this {
    const before = { tone: this.tone, lean: this.lean, flap: this.flap }
    Object.assign(this, change)
    work()
    Object.assign(this, before)
    return this
  }

  private corner(p: Point, u: number, v: number, w: number, h: number): void {
    const { at, along, angle, start = 0 } = this.flap
    this.places.push(...p)
    this.quads.push(u, v, w, h)
    this.flapsAt.push(...at, along)
    this.flapsBy.push(angle, start, this.lean, this.variant)
    this.tones.push(this.tone)
  }

  /** Four corners in a circle. Their edges get a fine fold line. */
  quad(a: Point, b: Point, c: Point, d: Point): this {
    const w = Math.max(length(a, b), length(d, c))
    const h = Math.max(length(a, d), length(b, c))
    const corners = [[a, 0, 0], [b, w, 0], [c, w, h], [a, 0, 0], [c, w, h], [d, 0, h]] as const
    for (const [p, u, v] of corners) this.corner(p, u, v, w, h)
    return this
  }

  triangle(a: Point, b: Point, c: Point): this {
    for (const p of [a, b, c]) this.corner(p, 0, 0, 0, 0)
    return this
  }

  /** A flat shape with holes. `place` puts a point of the drawing into the room. */
  face(outline: Flat[], holes: Flat[][], place: (u: number, v: number) => Point): this {
    const rings = [outline, ...holes]
    const all = rings.flat()
    const vectors = rings.map((ring) => ring.map(([u, v]) => new Vector2(u, v)))
    for (const triangle of ShapeUtils.triangulateShape(vectors[0]!, vectors.slice(1))) {
      for (const index of triangle) this.corner(place(...all[index]!), 0, 0, 0, 0)
    }
    return this
  }

  /** A shape cut out of thick paper: front, back and all cut edges. `depth` pushes the second side away along `out`. */
  card(outline: Flat[], place: (u: number, v: number) => Point, out: Point = [0, 0, THICK], holes: Flat[][] = []): this {
    const back = (u: number, v: number): Point => add(place(u, v), out)
    this.face(outline, holes, place)
    this.face(outline, holes, back)
    for (const ring of [outline, ...holes]) {
      ring.forEach((point, i) => {
        const next = ring[(i + 1) % ring.length]!
        this.quad(place(...point), place(...next), back(...next), back(...point))
      })
    }
    return this
  }

  /** A box without a bottom, because nobody sees it. */
  box(w: number, h: number, d: number, [x, y, z]: Point = [0, 0, 0], bottom = false): this {
    const [l, r, b, t, n, f] = [x - w / 2, x + w / 2, y, y + h, z - d / 2, z + d / 2]
    this.quad([l, t, f], [r, t, f], [r, t, n], [l, t, n])
    this.quad([l, b, f], [r, b, f], [r, t, f], [l, t, f])
    this.quad([r, b, n], [l, b, n], [l, t, n], [r, t, n])
    this.quad([l, b, n], [l, b, f], [l, t, f], [l, t, n])
    this.quad([r, b, f], [r, b, n], [r, t, n], [r, t, f])
    if (bottom) this.quad([l, b, n], [r, b, n], [r, b, f], [l, b, f])
    return this
  }

  /** A many-sided level plate with a visible edge. */
  plate(sides: number, r: number, y: number, thick = THICK, [x, z]: Flat = [0, 0], turn = 0): this {
    const ring = circle(sides, r, turn).map(([u, v]) => [x + u, z + v] as const)
    this.face(ring, [], (u, v) => [u, y + thick, v])
    ring.forEach((p, i) => {
      const q = ring[(i + 1) % sides]!
      this.quad([p[0], y, p[1]], [q[0], y, q[1]], [q[0], y + thick, q[1]], [p[0], y + thick, p[1]])
    })
    return this
  }

  /** Side panels between two rings, for example a pleated cloth or a lamp. */
  rings(sides: number, low: { r: number; y: number }, high: { r: number; y: number }, pleat = 0, [x, z]: Flat = [0, 0], turn = 0): this {
    const at = (i: number, ring: { r: number; y: number }, deep: number): Point => {
      const a = turn + (i / sides) * 2 * Math.PI
      const r = ring.r + (i % 2 ? deep : -deep)
      return [x + Math.cos(a) * r, ring.y, z + Math.sin(a) * r]
    }
    for (let i = 0; i < sides; i++) this.quad(at(i, low, pleat), at(i + 1, low, pleat), at(i + 1, high, 0), at(i, high, 0))
    return this
  }

  geometry(): InstancedBufferGeometry {
    const result = new InstancedBufferGeometry()
    result.setAttribute('position', new BufferAttribute(new Float32Array(this.places), 3))
    result.setAttribute('aQuad', new BufferAttribute(new Float32Array(this.quads), 4))
    result.setAttribute('aFlapAt', new BufferAttribute(new Float32Array(this.flapsAt), 4))
    result.setAttribute('aFlapBy', new BufferAttribute(new Float32Array(this.flapsBy), 4))
    result.setAttribute('aTone', new BufferAttribute(new Float32Array(this.tones), 1))
    return result
  }

  get corners(): number {
    return this.tones.length
  }
}

const length = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
export const add = (a: Point, b: Point): Point => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]

export const circle = (sides: number, r: number, turn = 0): Flat[] =>
  Array.from({ length: sides }, (_, i) => [Math.cos(turn + (i / sides) * 2 * Math.PI) * r, Math.sin(turn + (i / sides) * 2 * Math.PI) * r])

/** A rectangle, given by its middle at the lower edge. */
export const block = (x: number, y: number, w: number, h: number): Flat[] => [[x - w / 2, y], [x + w / 2, y], [x + w / 2, y + h], [x - w / 2, y + h]]

/** A line from left to right along an arch, for cut-outs between legs and for round corners. */
export function arc(cx: number, cy: number, rx: number, ry: number, from: number, to: number, steps = 6): Flat[] {
  return Array.from({ length: steps + 1 }, (_, i) => {
    const a = ((from + ((to - from) * i) / steps) * Math.PI) / 180
    return [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]
  })
}

/** An outline that is the same on both sides. Only its right half is drawn, from top to bottom. */
export const mirrored = (right: Flat[]): Flat[] => [...right, ...right.map(([u, v]) => [-u, v] as const).reverse()]
