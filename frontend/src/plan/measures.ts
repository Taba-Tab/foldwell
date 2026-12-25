/** Measuring lines for tents and dance floors. The same calculation as in backend/app/domain/planning/sheet.py. */

import { extent, isCover } from './parts'
import type { Piece } from './types'

type Rect = readonly [left: number, top: number, right: number, bottom: number]

export interface Measure {
  from: [number, number]
  to: [number, number]
  text: string
  /** Middle of the number. It moves along the line, or to the other side of the piece, until nothing is in its way. */
  at: [number, number]
}

const STEPS = [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8]
/** Height of a number, and half of its width per letter, in feet */
const HIGH = 3.6
const WIDE = 0.62

/** `hides`: so many feet of the sheet disappear behind a standing piece. `blocked`: places that cannot be seen at all. */
export function measuresOf(pieces: Piece[], blocked: Rect[] = [], hides = 0): Measure[] {
  const things = [...pieces.filter((piece) => !isCover(piece)).map((piece) => extent([piece])).map(([l, t, r, b]): Rect => [l, t - hides, r, b]), ...blocked]
  const isFree = ([l, t, r, b]: Rect) => !things.some(([left, top, right, bottom]) => left < r && right > l && top < b && bottom > t)

  const measure = (a: number, b: number, sides: readonly [near: number, out: 1 | -1][], along: boolean, needed = true): Measure[] => {
    const text = `${Math.round(b - a)} ft`
    const half = text.length * WIDE
    const options = sides.flatMap(([near, out]) => STEPS.map((step) => {
      const middle = a + (b - a) * step
      const far = near + out * HIGH
      const [low, high] = [Math.min(near, far), Math.max(near, far)]
      return { near, at: [middle, near + out * 1.7] as [number, number], room: (along ? [middle - half, low, middle + half, high] : [low, middle - half, high, middle + half]) as Rect }
    }))
    const found = options.find(({ room }) => isFree(room)) ?? (needed && !hides ? options[0]! : null)
    if (!found) return []
    const { near, at } = found
    return [along ? { from: [a, near], to: [b, near], text, at } : { from: [near, a], to: [near, b], text, at: [at[1], at[0]] }]
  }

  const known = new Set<string>()
  return pieces.flatMap((piece) => {
    if (piece.kind !== 'tent' && piece.kind !== 'dance-floor') return []
    const [left, top, right, bottom] = extent([piece])
    // The posts of the light frame stand 2 ft beside the dance floor.
    const gap = piece.kind === 'tent' ? 2.6 : 3.6
    // Two tents in one line need one number, as on every architect's plan. A dance floor between stage and bar gets none:
    // a number that nobody can read is worse than no number, and the list says the size as well.
    const lines: Measure[] = []
    const [along, across] = [`along ${left} ${right}`, `across ${top} ${bottom}`]
    if (!known.has(along)) lines.push(...measure(left, right, [[bottom + gap, 1], [top - gap, -1]], true, piece.kind === 'tent'))
    if (piece.kind === 'tent' && !known.has(across)) lines.push(...measure(top, bottom, [[left - gap, -1], [right + gap, 1]], false))
    known.add(along).add(across)
    return lines
  })
}
