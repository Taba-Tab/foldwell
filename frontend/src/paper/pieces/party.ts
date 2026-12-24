/** Floors, stage, bar, buffet, light and everything that keeps people warm or cool. */

import { type Cut, type Flat, type Point, Tone, arc, block, circle } from '../cut'

export function dancePanel(cut: Cut): void {
  cut.with({ tone: Tone.turned }, () => cut.box(3.94, 0.16, 3.94))
}

export function stageDeck(cut: Cut): void {
  cut.box(7.96, 0.12, 3.96, [0, 0.9, 0])
  cut.with({ tone: Tone.ink }, () => cut.box(7.8, 0.9, 3.8))
}

export function stageSteps(cut: Cut): void {
  for (const [y, z] of [[0, 0.5], [0.5, -0.45]] as const) cut.box(3, 0.5, 1, [0, y, z])
}

/** A tomato screen with a folded edge and two feet. */
export function backdrop(cut: Cut): void {
  cut.with({ tone: Tone.tomato }, () => {
    cut.card(block(0, 0, 7.98, 8.6), (x, y) => [x, y, 0], [0, 0, 0.16])
    for (const x of [-3.4, 3.4]) cut.card([[-1, 0], [0, 0], [0, 4]], (z, y) => [x, y, z], [0.13, 0, 0])
  })
  cut.with({ tone: Tone.butter }, () => cut.card([[-3.99, 8.6], [3.99, 8.6], [3.99, 9.05], [-3.99, 9.05]], (x, y) => [x, y, 0], [0, 0, 0.16]))
}

export function accessRamp(cut: Cut): void {
  const [w, d] = [1.5, 6]
  cut.quad([-w, 0.06, d], [w, 0.06, d], [w, 1.02, -d], [-w, 1.02, -d])
  cut.with({ tone: Tone.shade }, () => {
    for (const x of [-w, w]) cut.triangle([x, 0, d], [x, 0, -d], [x, 1.02, -d])
    for (const x of [-w, w]) {
      cut.card([[-d, 3.6], [d, 2.7], [d, 2.95], [-d, 3.85]], (z, y) => [x, y, z], [0.12, 0, 0])
      for (const z of [-5.6, -1.9, 1.9, 5.6]) cut.box(0.14, 2.9 + (0.9 * (d - z)) / (2 * d) - 0.1, 0.14, [x, 0, z])
    }
  })
}

/** Two mast halves folded to an edge, on a weight. */
export function lightPost(cut: Cut): void {
  cut.box(0.34, 11.2, 0.34)
  cut.with({ tone: Tone.ink }, () => cut.box(1.5, 0.35, 1.5))
  cut.with({ tone: Tone.tomato }, () => cut.rings(4, { r: 0.36, y: 11.2 }, { r: 0.02, y: 11.9 }, 0, [0, 0], Math.PI / 4))
}

export function uplight(cut: Cut): void {
  cut.with({ tone: Tone.ink }, () => cut.rings(6, { r: 0.34, y: 0 }, { r: 0.42, y: 0.62 }))
  cut.with({ tone: Tone.bulb }, () => cut.plate(6, 0.4, 0.58, 0.06))
}

export function powerBox(cut: Cut): void {
  cut.with({ tone: Tone.butter }, () => cut.box(1.5, 1.2, 1))
  cut.with({ tone: Tone.ink }, () => cut.box(0.9, 0.4, 0.06, [0, 0.4, 0.52]))
}

export function generator(cut: Cut): void {
  cut.with({ tone: Tone.tomato }, () => cut.box(5, 2.6, 3, [0, 0.4, 0]))
  cut.with({ tone: Tone.ink }, () => {
    for (let i = 0; i < 4; i++) cut.box(1.8, 0.16, 0.06, [-1.2, 1.1 + i * 0.42, 1.53])
    for (const x of [-1.6, 1.6]) cut.box(0.9, 0.42, 3.2, [x, 0, 0])
  })
  cut.with({ tone: Tone.shade }, () => cut.box(0.5, 1, 0.5, [1.8, 3, -0.7]))
}

/** The striped front folds up last, like the flap of a box. */
export function barCounter(cut: Cut): void {
  cut.with({ tone: Tone.butter }, () => cut.box(5.9, 3.3, 2))
  for (let i = 0; i < 6; i += 2) cut.quad([-2.95 + i * 0.983, 0, 1.03], [-1.967 + i * 0.983, 0, 1.03], [-1.967 + i * 0.983, 3.3, 1.03], [-2.95 + i * 0.983, 3.3, 1.03])
  cut.box(6, 0.18, 2.5, [0, 3.3, 0.1], true)
  cut.with({ tone: Tone.leaf }, () => {
    for (const [x, h] of [[-2.1, 0.95], [-1.75, 0.8], [-1.4, 1]] as const) bottle(cut, x, 3.48, -0.45, h)
  })
  cut.with({ tone: Tone.sky }, () => {
    for (const x of [0.9, 1.3, 1.7, 2.1]) cut.rings(6, { r: 0.1, y: 3.48 }, { r: 0.16, y: 3.88 }, 0, [x, 0.25])
  })
}

function bottle(cut: Cut, x: number, y: number, z: number, h: number): void {
  const right: Flat[] = [[0.14, 0], [0.14, h * 0.55], [0.05, h * 0.75], [0.05, h]]
  cut.card([...right, ...right.map(([u, v]) => [-u, v] as const).reverse()], (u, v) => [x + u, y + v, z], [0, 0, 0.12])
}

export function drinkTub(cut: Cut): void {
  cut.with({ tone: Tone.kraft }, () => cut.rings(12, { r: 0.85, y: 0 }, { r: 1.08, y: 1.5 }))
  cut.with({ tone: Tone.sky }, () => cut.plate(12, 1.02, 1.28, 0.06))
  cut.with({ tone: Tone.leaf }, () => {
    for (const [x, z] of [[-0.4, 0.2], [0.3, 0.45], [0.35, -0.35], [-0.2, -0.5]] as const) bottle(cut, x, 1.3, z, 0.7)
  })
}

export function buffetCounter(cut: Cut): void {
  const [w, d] = [3.98, 1.25]
  cut.with({ tone: Tone.tomato }, () => {
    for (let i = 0; i < 8; i++) {
      const [a, b] = [-w + (i * w) / 4, -w + ((i + 1) * w) / 4]
      const deep = i % 2 ? 0.14 : 0
      cut.quad([a, 0.04, d + 0.14 - deep], [b, 0.04, d + deep], [b, 2.9, d], [a, 2.9, d])
      cut.quad([b, 0.04, -d - deep], [a, 0.04, -d - 0.14 + deep], [a, 2.9, -d], [b, 2.9, -d])
    }
    for (const s of [-1, 1]) cut.quad([s * (w + 0.1), 0.04, d], [s * (w + 0.1), 0.04, -d], [s * w, 2.9, -d], [s * w, 2.9, d])
  })
  cut.box(8, 0.14, 2.56, [0, 2.88, 0])
}

/** A half round lid over a tray. */
export function chafingDish(cut: Cut): void {
  cut.with({ tone: Tone.sky }, () => {
    const lid = arc(0, 0.35, 0.62, 0.62, 0, 180, 6)
    cut.card(lid, (z, y) => [-0.85, y, z], [1.7, 0, 0])
  })
  cut.with({ tone: Tone.ink }, () => {
    cut.box(1.9, 0.3, 1.36, [0, 0.06, 0])
    cut.box(0.5, 0.14, 0.14, [0, 1.0, 0])
  })
}

export function heater(cut: Cut): void {
  cut.with({ tone: Tone.ink }, () => {
    cut.rings(8, { r: 0.85, y: 0 }, { r: 0.7, y: 1.1 })
    cut.plate(8, 0.7, 1.06, 0.08)
    cut.box(0.2, 5.6, 0.2, [0, 1.1, 0])
  })
  cut.with({ tone: Tone.tomato }, () => cut.rings(8, { r: 0.32, y: 6.2 }, { r: 0.42, y: 7 }))
  cut.with({ lean: 0 }, () => {
    cut.rings(12, { r: 1.45, y: 7 }, { r: 0.25, y: 7.7 }, 0.05)
    cut.with({ tone: Tone.shade }, () => cut.rings(12, { r: 1.42, y: 6.96 }, { r: 0.25, y: 7.55 }, 0.05))
  })
}

export function umbrella(cut: Cut): void {
  cut.with({ tone: Tone.kraft }, () => cut.box(0.18, 8.2, 0.18))
  for (let i = 0; i < 8; i++) {
    const at = (j: number, r: number, y: number): Point => [Math.cos((j / 8) * 2 * Math.PI) * r, y, Math.sin((j / 8) * 2 * Math.PI) * r]
    cut.with({ tone: i % 2 ? Tone.tomato : Tone.paper }, () => {
      cut.triangle(at(i, 4.1, 6.9), at(i + 1, 4.1, 6.9), [0, 8.4, 0])
      cut.triangle(at(i, 4.05, 6.76), at(i + 1, 4.05, 6.76), [0, 8.26, 0])
      cut.quad(at(i, 4.12, 6.35), at(i + 1, 4.12, 6.35), at(i + 1, 4.1, 6.9), at(i, 4.1, 6.9))
    })
  }
}

export function fan(cut: Cut): void {
  cut.with({ tone: Tone.ink }, () => {
    cut.plate(8, 0.8, 0, 0.18)
    cut.box(0.18, 4, 0.18)
    cut.card(circle(16, 1.2).map(([u, v]) => [u, v + 4.9] as const), (x, y) => [x, y, 0.15], [0, 0, 0.14], [circle(16, 1.02).map(([u, v]) => [u, v + 4.9] as const)])
  })
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2
    const at = (b: number, r: number, z: number): Point => [Math.cos(a + b) * r, 4.9 + Math.sin(a + b) * r, z]
    cut.quad([0, 4.9, 0.1], at(-0.2, 0.92, 0.02), at(0.32, 0.92, 0.34), at(0.6, 0.3, 0.3))
  }
}

/** A square sail with two high and two low corners. */
export function shadeSail(cut: Cut): void {
  const corner = (x: number, z: number) => (x * z > 0 ? 10.4 : 7.8)
  const steps = 8
  const at = (i: number, j: number): Point => {
    const [u, v] = [i / steps, j / steps]
    const [x, z] = [(u - 0.5) * 12, (v - 0.5) * 12]
    // The edges are cut in a curve, so that the sail stays tight.
    const pull = (t: number) => 0.9 * 4 * t * (1 - t)
    const y = corner(-1, -1) * (1 - u) * (1 - v) + corner(1, -1) * u * (1 - v) + corner(-1, 1) * (1 - u) * v + corner(1, 1) * u * v
    return [x * (1 - (pull(v) * 2 * Math.abs(u - 0.5)) / 6), y, z * (1 - (pull(u) * 2 * Math.abs(v - 0.5)) / 6)]
  }
  for (let i = 0; i < steps; i++) {
    cut.with({ tone: i % 2 ? Tone.butter : Tone.paper }, () => {
      for (let j = 0; j < steps; j++) cut.quad(at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1))
    })
  }
  for (const x of [-6, 6]) for (const z of [-6, 6]) cut.box(0.3, corner(x, z) + 0.2, 0.3, [x, 0, z])
}

/** Side wall of a tent: pleats every 20 inches and a window. Its width is 1 and gets stretched. */
export function sideWall(cut: Cut): void {
  const folds = 12
  for (let i = 0; i < folds; i++) {
    const [a, b] = [i / folds - 0.5, (i + 1) / folds - 0.5]
    const deep = i % 2 ? 0.16 : -0.16
    const window = i > 1 && i < 10
    const pane = (y0: number, y1: number) => cut.quad([a, y0, deep], [b, y0, -deep], [b, y1, -deep], [a, y1, deep])
    if (!window) pane(0.05, 8)
    else {
      pane(0.05, 3.4)
      cut.with({ tone: Tone.sky }, () => pane(3.4, 6.4))
      pane(6.4, 8)
    }
  }
}

/** Mixer, two record players and two speakers on stands. */
export function djGear(cut: Cut): void {
  cut.with({ tone: Tone.ink }, () => {
    cut.box(1.3, 0.35, 1.3)
    for (const x of [-1.6, 1.6]) cut.box(1.5, 0.3, 1.4, [x, 0, 0])
  })
  for (const x of [-1.6, 1.6]) cut.with({ tone: Tone.tomato }, () => cut.plate(10, 0.52, 0.3, 0.06, [x, 0]))
  for (const x of [-4.4, 4.4]) {
    cut.with({ tone: Tone.shade }, () => cut.box(0.2, 1.6, 0.2, [x, -2.5, -0.4]))
    cut.with({ tone: Tone.ink }, () => cut.box(1.5, 2.6, 1.3, [x, -0.9, -0.4]))
    cut.with({ tone: Tone.butter }, () => {
      const disc = (y: number, r: number) => cut.face(circle(10, r).map(([u, v]) => [u + x, v + y] as const), [], (u, v) => [u, v, 0.27])
      disc(-0.2, 0.48)
      disc(0.95, 0.3)
    })
  }
}

/** A lantern from pleated paper rings, with a string to the roof. */
export function lantern(cut: Cut): void {
  cut.with({ tone: Tone.lantern, lean: 0 }, () => {
    const layers = 8
    const at = (i: number) => {
      const a = Math.PI * (0.08 + (0.84 * i) / layers)
      return { r: Math.sin(a) * 1.05 + (i % 2 ? 0.08 : 0), y: -Math.cos(a) * 1.0 }
    }
    for (let i = 0; i < layers; i++) cut.rings(14, at(i), at(i + 1))
    cut.plate(14, at(0).r, at(0).y, 0.02)
  })
  cut.with({ tone: Tone.ink }, () => cut.box(0.06, 2.6, 0.06, [0, 0.95, 0]))
}

/** A bulb of a light string: a small folded diamond. */
export function bulb(cut: Cut): void {
  cut.with({ tone: Tone.bulb, lean: 0 }, () => {
    cut.rings(5, { r: 0.02, y: -0.36 }, { r: 0.27, y: 0 })
    cut.rings(5, { r: 0.27, y: 0 }, { r: 0.06, y: 0.26 })
  })
}
