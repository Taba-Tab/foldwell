/** Roof, poles, ridge and flags of the tents. */

import { InstancedBufferGeometry, BufferAttribute } from 'three'

import { Cut, Tone } from '../cut'
import { TENTS } from '@/plan/parts'

export const FACET = 2.5
const STEPS = [0, 0.3, 0.62, 1]

/** Height of the edge and of the ridge. The ridge is the height in the catalog. */
export const heights = (width: number): [edge: number, ridge: number] => (width === 20 ? [8, 14] : width === 30 ? [8.5, 17] : [9, 20.5])

/**
 * One half of the roof goes around the front, the other one around the back. Both start in the middle of the left side.
 * A stripe has its fold in the middle, so the corners of the tent are folds as well.
 */
export function roof(size: string): InstancedBufferGeometry {
  const [width, length] = TENTS[size]!
  const facets = Math.round((width + length) / FACET)
  const place: number[] = []
  const quad: number[] = []
  const look: number[] = []
  const tone: number[] = []
  const corner = (way: number, t: number, half: number, crest: number, hang: number, side: number, u: number, v: number, slot: number) => {
    place.push(way, t, half)
    look.push(crest, hang, side, 0)
    quad.push(u, v, FACET, 6)
    tone.push(slot)
  }
  for (const half of [-1, 1]) {
    for (let j = 0; j < facets; j++) {
      const slot = ((j + 1) >> 1) % 2 ? Tone.butter : Tone.paper
      const crest = (i: number) => (i % 2 ? -1 : 1)
      const hang = (i: number) => (i % 2 ? 1.15 : 1.85)
      const [a, b] = [j * FACET, (j + 1) * FACET]
      for (const side of [0, 1]) {
        const strip = (low: number, high: number, v0: number, v1: number) => {
          const p = [[a, low, 0, v0, j], [b, low, FACET, v0, j + 1], [b, high, FACET, v1, j + 1], [a, high, 0, v1, j]] as const
          for (const i of [0, 1, 2, 0, 2, 3]) {
            const [way, t, u, v, edge] = p[i]!
            corner(way, t, half, crest(edge), hang(edge), side, u, v, slot)
          }
        }
        // The hanging edge starts with a fold of its own.
        strip(-1, 0, 0, 6)
        for (let s = 0; s + 1 < STEPS.length; s++) strip(STEPS[s]!, STEPS[s + 1]!, s ? 3 : 0, s + 2 < STEPS.length ? 3 : 6)
      }
    }
  }
  const geometry = new InstancedBufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(place), 3))
  geometry.setAttribute('aRoof', new BufferAttribute(new Float32Array(look), 4))
  geometry.setAttribute('aQuad', new BufferAttribute(new Float32Array(quad), 4))
  geometry.setAttribute('aTone', new BufferAttribute(new Float32Array(tone), 1))
  return geometry
}

/** A pole folded from one strip, with a foot plate. Its height is 1 ft and gets stretched by the caller through its own kit. */
export const pole = (height: number) => (cut: Cut): void => {
  cut.box(0.42, height, 0.42)
  cut.with({ tone: Tone.shade }, () => cut.box(1, 0.12, 1))
}

export function flag(cut: Cut): void {
  cut.box(0.16, 5.2, 0.16)
  cut.with({ tone: Tone.tomato }, () => {
    // Two folds make it look as if there was a little wind.
    const at = (t: number, up: number): [number, number, number] => [0.08 + 3.4 * t, 5.1 - 0.85 * t - (1 - up) * 1.9 * (1 - t), Math.sin(t * 5) * 0.28]
    for (const [a, b] of [[0, 0.36], [0.36, 0.7], [0.7, 1]] as const) cut.quad(at(a, 0), at(b, 0), at(b, 1), at(a, 1))
  })
}

/** On hard ground a tent stands on steel plates, on grass it is held by stakes. */
export function weight(cut: Cut): void {
  cut.with({ tone: Tone.ink }, () => {
    cut.box(1.9, 0.55, 1.9)
    cut.box(1.5, 0.5, 1.5, [0, 0.55, 0])
  })
}

export function stake(cut: Cut): void {
  cut.with({ tone: Tone.butter }, () => cut.box(0.26, 0.9, 0.26))
}
