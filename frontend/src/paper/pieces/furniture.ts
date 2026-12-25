/** Tables, chairs, cloths and sofas, cut from paper. Sizes in feet. Somebody who sits on a chair or sofa looks to -z, like in the drawing from above. */

import { type Cut, type Flat, type Point, Tone, arc, block, circle } from '../cut'

const HALF = Math.PI / 2

/** A flat bar in the side view of a chair, from one point to another. */
function bar(cut: Cut, x: number, a: Flat, b: Flat, wide: number, thick = 0.13): void {
  const [dz, dy] = [b[0] - a[0], b[1] - a[1]]
  const size = Math.hypot(dz, dy)
  const [nz, ny] = [(-dy / size) * (wide / 2), (dz / size) * (wide / 2)]
  const outline: Flat[] = [[a[0] + nz, a[1] + ny], [b[0] + nz, b[1] + ny], [b[0] - nz, b[1] - ny], [a[0] - nz, a[1] - ny]]
  cut.card(outline, (z, y) => [x - thick / 2, y, z], [thick, 0, 0])
}

/** A back rest that leans a little, with slots cut out of it. */
function back(cut: Cut, width: number, low: number, high: number, z: number, slots: Flat[][], round = 0.25): void {
  const lean = 0.16
  const w = width / 2
  const outline: Flat[] = [[-w, low], [w, low], ...arc(w - round, high - round, round, round, 0, 90, 3), ...arc(-w + round, high - round, round, round, 90, 180, 3)]
  cut.card(outline, (x, y) => [x, y, z + (y - low) * lean], [0, 0, 0.12], slots)
}

/** White folding chair with a soft seat: two crossed legs on each side. */
export function resinChair(cut: Cut): void {
  for (const side of [-0.66, 0.66]) {
    bar(cut, side, [-0.62, 0], [0.72, 2.0], 0.17)
    bar(cut, side, [0.7, 0], [-0.6, 1.55], 0.17)
  }
  back(cut, 1.45, 1.78, 2.95, 0.6, [block(0, 2.02, 1.05, 0.13), block(0, 2.32, 1.05, 0.13)])
  cut.with({ tone: Tone.butter }, () => cut.box(1.36, 0.2, 1.36, [0, 1.42, 0]))
}

/** Slim wooden chair with thin bars in the back and an ivory cushion. */
export function chiavariChair(cut: Cut): void {
  cut.with({ tone: Tone.kraft }, () => {
    for (const x of [-0.58, 0.58]) {
      bar(cut, x, [-0.58, 0], [-0.58, 1.5], 0.13)
      bar(cut, x, [0.72, 0], [0.6, 1.5], 0.13)
    }
    const slots = [-0.3, 0, 0.3].map((x) => block(x, 1.95, 0.17, 0.72))
    back(cut, 1.3, 1.45, 3.05, 0.58, slots, 0.12)
    cut.box(1.3, 0.12, 1.3, [0, 1.4, 0])
  })
  cut.box(1.14, 0.17, 1.12, [0, 1.52, -0.04])
}

/** Plain folding chair with a closed back. */
export function foldingChair(cut: Cut): void {
  cut.with({ tone: Tone.sky }, () => {
    for (const side of [-0.66, 0.66]) {
      bar(cut, side, [-0.62, 0], [0.72, 2.0], 0.15)
      bar(cut, side, [0.7, 0], [-0.6, 1.5], 0.15)
    }
    back(cut, 1.45, 2.0, 2.75, 0.62, [])
    cut.box(1.4, 0.13, 1.3, [0, 1.42, 0])
  })
}

export function barStool(cut: Cut): void {
  cut.with({ tone: Tone.kraft }, () => {
    for (let i = 0; i < 4; i++) {
      const a = HALF * i + 0.78
      const [x, z] = [Math.cos(a), Math.sin(a)]
      cut.quad([x * 0.62 - z * 0.08, 0, z * 0.62 + x * 0.08], [x * 0.62 + z * 0.08, 0, z * 0.62 - x * 0.08], [x * 0.36 + z * 0.08, 2.3, z * 0.36 - x * 0.08], [x * 0.36 - z * 0.08, 2.3, z * 0.36 + x * 0.08])
    }
    cut.rings(8, { r: 0.5, y: 0.8 }, { r: 0.5, y: 0.92 })
  })
  cut.with({ tone: Tone.butter }, () => cut.plate(10, 0.58, 2.3, 0.2))
}

/** Four legs from folded strips, for tables without a cloth. */
function legs(cut: Cut, w: number, d: number, h: number): void {
  for (const x of [-w / 2, w / 2]) for (const z of [-d / 2, d / 2]) cut.box(0.2, h, 0.2, [x, 0, z])
}

export const roundTable = (r: number) => (cut: Cut): void => {
  cut.with({ tone: Tone.wood }, () => legs(cut, r, r, 2.3))
  cut.with({ tone: Tone.kraft }, () => cut.plate(20, r, 2.32, 0.18))
}

export const longTable = (w: number) => (cut: Cut): void => {
  cut.with({ tone: Tone.wood }, () => legs(cut, w - 1.2, 1.9, 2.3))
  cut.with({ tone: Tone.kraft }, () => cut.box(w, 0.18, 2.5, [0, 2.32, 0], true))
}

export function highTable(cut: Cut): void {
  cut.with({ tone: Tone.wood }, () => {
    cut.box(0.28, 3.3, 0.28)
    cut.plate(8, 0.85, 0, 0.14)
  })
  cut.with({ tone: Tone.kraft }, () => cut.plate(14, 1.25, 3.32, 0.18))
}

/** A cloth that falls to the ground in pleats. While it is folded, it lies on the sheet as a flat star. */
export function roundCloth(cut: Cut): void {
  cut.with({ lean: 0 }, () => {
    cut.rings(36, { r: 2.86, y: 0.04 }, { r: 2.52, y: 2.5 }, 0.17)
    cut.plate(36, 2.52, 2.46, 0.08)
  })
}

export function longCloth(cut: Cut): void {
  const [w, d, h, out] = [4.02, 1.28, 2.52, 0.2]
  // The skirt has a fold every foot, the corners hang a little further out.
  const line: Flat[] = []
  const side = (from: Flat, to: Flat, steps: number, away: Flat) => {
    for (let i = 0; i < steps; i++) {
      const t = i / steps
      const deep = i % 2 ? 0.1 : 0
      line.push([from[0] + (to[0] - from[0]) * t + away[0] * deep, from[1] + (to[1] - from[1]) * t + away[1] * deep])
    }
  }
  side([-w, d], [w, d], 8, [0, 1])
  side([w, d], [w, -d], 4, [1, 0])
  side([w, -d], [-w, -d], 8, [0, -1])
  side([-w, -d], [-w, d], 4, [-1, 0])
  line.forEach((p, i) => {
    const q = line[(i + 1) % line.length]!
    const low = ([x, z]: Flat): Point => [x + Math.sign(x) * (Math.abs(x) > w - 0.01 ? out : 0), 0.04, z + Math.sign(z) * (Math.abs(z) > d - 0.01 ? out : 0)]
    cut.quad(low(p), low(q), [q[0], h, q[1]], [p[0], h, p[1]])
  })
  cut.face(line, [], (x, z) => [x, h, z])
}

export function highCloth(cut: Cut): void {
  cut.with({ lean: 0 }, () => {
    cut.rings(16, { r: 1.28, y: 0.04 }, { r: 0.44, y: 1.9 }, 0.12)
    cut.rings(16, { r: 0.44, y: 1.9 }, { r: 1.26, y: 3.36 }, 0.05)
    cut.plate(16, 1.27, 3.36, 0.14)
    cut.with({ tone: Tone.tomato }, () => cut.rings(10, { r: 0.52, y: 1.76 }, { r: 0.52, y: 2.06 }))
  })
}

export function runner(cut: Cut): void {
  cut.with({ tone: Tone.tomato }, () => {
    cut.box(8.1, 0.05, 0.9, [0, 2.54, 0])
    for (const s of [-1, 1]) cut.quad([s * 4.08, 1.5, -0.45], [s * 4.08, 1.5, 0.45], [s * 4.06, 2.56, 0.45], [s * 4.06, 2.56, -0.45])
  })
}

/** Eight folded napkins that stand around a small paper flower. */
export function napkins(cut: Cut): void {
  cut.with({ tone: Tone.tomato, lean: 0 }, () => {
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * 2 * Math.PI + 0.39
      const [c, s] = [Math.cos(a), Math.sin(a)]
      const at = (r: number, side: number, y: number): Point => [c * r - s * side, y, s * r + c * side]
      cut.quad(at(1.55, -0.24, 0), at(1.98, -0.24, 0), at(1.98, 0, 0.5), at(1.55, 0, 0.5))
      cut.quad(at(1.98, 0.24, 0), at(1.55, 0.24, 0), at(1.55, 0, 0.5), at(1.98, 0, 0.5))
    }
  })
  flower(cut, 0, 0, 0, 0.62)
}

/** Pointed petals around a butter middle. */
export function flower(cut: Cut, x: number, y: number, z: number, r: number): void {
  cut.with({ tone: Tone.leaf, lean: 0 }, () => {
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * 2 * Math.PI
      const at = (b: number, d: number, h: number): Point => [x + Math.cos(a + b) * d, y + h, z + Math.sin(a + b) * d]
      cut.quad([x, y + 0.02, z], at(-0.42, r * 0.7, r * 0.5), at(0, r * 1.2, r * 0.75), at(0.42, r * 0.7, r * 0.5))
    }
  })
  cut.with({ tone: Tone.butter, lean: 0 }, () => cut.rings(6, { r: r * 0.42, y: y + r * 0.3 }, { r: 0.02, y: y + r * 1.05 }, 0, [x, z]))
}

/** Seat, back and arms as folded boxes, with a visible gap between the cushions. */
const seat = (w: number, places: number, tone: 2 | 6) => (cut: Cut): void => {
  cut.with({ tone }, () => {
    cut.box(w, 1.0, 2.7, [0, 0.25, -0.1])
    cut.box(w, 1.7, 0.5, [0, 1.0, 1.2])
    for (const s of [-1, 1]) cut.box(0.45, 1.75, 2.85, [s * (w / 2 - 0.22), 0.25, -0.05])
  })
  const inner = (w - 1) / places
  for (let i = 0; i < places; i++) cut.box(inner - 0.08, 0.32, 2.1, [(i - (places - 1) / 2) * inner, 1.25, -0.2])
  cut.with({ tone: Tone.kraft }, () => {
    for (const x of [-w / 2 + 0.3, w / 2 - 0.3]) for (const z of [-1.2, 1.1]) cut.box(0.2, 0.26, 0.2, [x, 0, z])
  })
}
export const sofa = seat(6, 3, Tone.tomato)
export const armchair = seat(3, 1, Tone.tomato)

export function coffeeTable(cut: Cut): void {
  cut.with({ tone: Tone.wood }, () => legs(cut, 2.8, 1.4, 1.2))
  cut.with({ tone: Tone.kraft }, () => cut.box(3.5, 0.18, 2, [0, 1.2, 0]))
  flower(cut, 0.6, 1.38, 0, 0.42)
}

/** The free place at a table: only a mark on the ground, with the wheelchair sign cut out of paper. */
export function wheelchairPlace(cut: Cut): void {
  cut.with({ tone: Tone.sky, lean: 0 }, () => cut.plate(4, 1.5, 0, 0.05, [0, 0], Math.PI / 4))
  const ring = circle(12, 0.62)
  const hole = circle(12, 0.42)
  cut.with({ tone: Tone.ink, lean: 0 }, () => {
    cut.face(ring.map(([u, v]) => [u, v + 0.18] as const), [hole.map(([u, v]) => [u, v + 0.18] as const)], (u, v) => [u, 0.09, v])
    cut.face(block(0.02, -0.85, 0.2, 0.95), [], (u, v) => [u, 0.1, v])
    cut.face(block(0.3, -0.1, 0.6, 0.18), [], (u, v) => [u, 0.1, v])
  })
}
