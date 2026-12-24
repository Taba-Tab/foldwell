/** Distances and neighbors on the sheet. Everything in feet. */

import type { Measure } from '@/plan/measures'
import { bounds, isCover } from '@/plan/parts'
import type { Piece } from '@/plan/types'

type Rect = readonly [left: number, top: number, right: number, bottom: number]

/** The free ground between two rectangles, with the two points where they are closest. */
function between(a: Rect, b: Rect): { gap: number; from: [number, number]; to: [number, number] } {
  const near = (low: 0 | 1): [number, number] => {
    const high = (low + 2) as 2 | 3
    if (a[high] < b[low]) return [a[high], b[low]]
    if (b[high] < a[low]) return [a[low], b[high]]
    const middle = (Math.max(a[low], b[low]) + Math.min(a[high], b[high])) / 2
    return [middle, middle]
  }
  const [x1, x2] = near(0)
  const [y1, y2] = near(1)
  return { gap: Math.hypot(x2 - x1, y2 - y1), from: [x1, y1], to: [x2, y2] }
}

/** The measuring line to the piece that stands closest. Tents are measured to other tents, and tables to other things on the ground. */
export function distanceLine(piece: Piece, others: Piece[]): Measure | null {
  const mine = bounds(piece)
  const found = others.filter((other) => other.id !== piece.id && isCover(other) === isCover(piece)).map((other) => between(mine, bounds(other)))
  const closest = found.sort((a, b) => a.gap - b.gap)[0]
  if (!closest || closest.gap < 0.3 || closest.gap > 60) return null
  const { from, to, gap } = closest
  const upright = Math.abs(from[0] - to[0]) < 0.01
  const middle: [number, number] = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2]
  return { from, to, text: `${Math.round(gap * 2) / 2} ft`, at: upright ? [middle[0] - 1.8, middle[1]] : [middle[0], middle[1] - 1.8] }
}

/** What moves together: a tent takes along everything that stands in it, and light strings the floor below them. */
export function together(piece: Piece, pieces: Piece[], alone: boolean): string[] {
  if (alone || !isCover(piece)) return [piece.id]
  const [left, top, right, bottom] = bounds(piece)
  const inside = pieces.filter((other) => other.id !== piece.id && other.kind !== 'tent' && other.x > left && other.x < right && other.y > top && other.y < bottom)
  return [piece.id, ...inside.map((other) => other.id)]
}

/** The next piece in the direction of an arrow key. Straight ahead counts more than a little to the side. */
export function neighbor(piece: Piece, pieces: Piece[], [dx, dy]: readonly [number, number]): Piece | null {
  let best: Piece | null = null
  let least = Infinity
  for (const other of pieces) {
    if (other.id === piece.id) continue
    const [x, y] = [other.x - piece.x, other.y - piece.y]
    const ahead = x * dx + y * dy
    const aside = Math.abs(x * dy) + Math.abs(y * dx)
    if (ahead <= 0.5 || aside > ahead * 2.2) continue
    const cost = ahead + aside * 1.7
    if (cost < least) [best, least] = [other, cost]
  }
  return best
}

export const ARROWS: Record<string, readonly [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }
