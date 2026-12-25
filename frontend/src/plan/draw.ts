/** The plan from above as a few SVG paths. One path for each kind of line keeps even a plan for 300 guests light. */

import { type Part, type Shape, extent, isCover, parts, symbol, turned } from './parts'
import type { Piece } from './types'

export const LOOKS = ['fill', 'dash', 'thin', 'main'] as const
export type Look = (typeof LOOKS)[number]
export type Paths = Record<Look, string>

const short = (value: number) => String(Math.round(value * 100) / 100)

function pathOf([name, , ...v]: Shape, part: Part): string {
  const stretch = part.length || 1
  const at = (x: number, y: number): [number, number] => {
    const [px, py] = turned(x * stretch, y, part.turn)
    return [part.x + px, part.y + py]
  }
  if (name === 'circle') {
    const [x, y] = at(v[0]!, v[1]!)
    const r = v[2]!
    return `M${short(x - r)} ${short(y)}a${r} ${r} 0 1 0 ${short(2 * r)} 0a${r} ${r} 0 1 0 ${short(-2 * r)} 0`
  }
  const corners = (points: [number, number][]) => points.map((point) => at(...point).map(short).join(' ')).join('L')
  if (name === 'rect') {
    const [x, y, w, d] = [v[0]!, v[1]!, v[2]! / 2, v[3]! / 2]
    return `M${corners([[x - w, y - d], [x + w, y - d], [x + w, y + d], [x - w, y + d]])}Z`
  }
  return `M${corners(Array.from({ length: v.length / 2 }, (_, i) => [v[2 * i]!, v[2 * i + 1]!]))}`
}

function add(paths: Paths, all: Part[]): void {
  for (const part of all) for (const shape of symbol(part.code)) paths[shape[1]] += pathOf(shape, part)
}

/** One piece around its own middle, not turned. Moving it then only changes a transform. */
export function piecePaths(piece: Piece): Paths {
  const paths: Paths = { fill: '', dash: '', thin: '', main: '' }
  add(paths, parts(piece))
  return paths
}

/** A whole drawing, for small pictures of a plan. */
export function drawingPaths(pieces: Piece[]): Paths {
  const paths: Paths = { fill: '', dash: '', thin: '', main: '' }
  for (const piece of [...pieces].sort((a, b) => Number(isCover(a)) - Number(isCover(b)))) {
    add(paths, parts(piece).map((part) => {
      const [x, y] = turned(part.x, part.y, piece.turn)
      return { ...part, x: piece.x + x, y: piece.y + y, turn: part.turn + piece.turn }
    }))
  }
  return paths
}

export interface Yard { width: number; depth: number; x: number; y: number }
export type Frame = [x: number, y: number, width: number, height: number]

/** The part of the sheet that shows everything, with some free paper around it. */
/** An umbrella reaches this far over the edge of its high table. */
const UMBRELLA = 3.4

export function frameOf(pieces: Piece[], yard: Yard | null = null, edge = 6): Frame {
  let [left, top, right, bottom] = extent(pieces)
  for (const piece of pieces) {
    if (piece.size !== 'umbrella') continue
    const [l, t, r, b] = extent([piece])
    ;[left, top, right, bottom] = [Math.min(left, l - UMBRELLA), Math.min(top, t - UMBRELLA), Math.max(right, r + UMBRELLA), Math.max(bottom, b + UMBRELLA)]
  }
  if (yard) {
    left = Math.min(left, yard.x - yard.width / 2)
    right = Math.max(right, yard.x + yard.width / 2)
    top = Math.min(top, yard.y - yard.depth / 2)
    bottom = Math.max(bottom, yard.y + yard.depth / 2)
  }
  return [left - edge, top - edge, right - left + 2 * edge, bottom - top + 2 * edge]
}
