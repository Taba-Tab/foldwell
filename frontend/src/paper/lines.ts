/** White lines: the plan on the sheet, measurements, and the part of a tent that is still a drawing. */

import { BufferAttribute, DynamicDrawUsage, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, type RawShaderMaterial } from 'three'

import { type Shape, SYMBOLS, isCover, parts, symbol, turned } from '@/plan/parts'
import type { Piece } from '@/plan/types'

import { type Measure } from '@/plan/measures'

import type { Cast, Standing } from './cast'
import { FACET } from './pieces/tent'

type Point = [x: number, y: number, z: number]
/** from, to, width, strength, dash, seconds for drawing */
export type Line = [from: Point, to: Point, width: number, strength: number, dash: number, draw: number]

interface Drawn {
  lines: Line[]
  begin: number
  stands: number
  leaves: number
  keep: number
}

const NEVER = 1e9
const LOOKS = { main: [0.2, 0.95, 0], thin: [0.13, 0.55, 0], dash: [0.16, 0.8, 2.6], fill: [0.3, 0.95, 0] } as const
const STEPS = 22

/** The outline of a shape as single lines. */
function linesOf(shape: Shape, x: number, y: number, turn: number, stretch: number, wide: number): Line[] {
  const [name, look, ...n] = shape
  const [width, strength, dash] = LOOKS[look]
  let points: [number, number][]
  if (name === 'rect') {
    const [px, py, w, d] = n as [number, number, number, number]
    points = [[px - w / 2, py - d / 2], [px + w / 2, py - d / 2], [px + w / 2, py + d / 2], [px - w / 2, py + d / 2], [px - w / 2, py - d / 2]]
  } else if (name === 'circle') {
    const [px, py, r] = n as [number, number, number]
    points = Array.from({ length: STEPS + 1 }, (_, i) => [px + Math.cos((i / STEPS) * 2 * Math.PI) * r, py + Math.sin((i / STEPS) * 2 * Math.PI) * r])
  } else points = Array.from({ length: n.length / 2 }, (_, i) => [n[2 * i]!, n[2 * i + 1]!])
  const placed = points.map(([px, py]): Point => {
    const [dx, dy] = turned(px * stretch, py, turn)
    return [x + dx, 0, y + dy]
  })
  return placed.slice(1).map((to, i): Line => [placed[i]!, to, width * wide, strength, dash, name === 'circle' ? 0.25 : 0.32])
}


export class Drawing {
  /** Width of all lines, 1 for a whole event */
  fine = 1
  readonly sheet: LineMesh
  readonly air: LineMesh
  private readonly drawn = new Map<string, Drawn>()

  constructor(material: RawShaderMaterial) {
    this.sheet = new LineMesh(material, 3000)
    this.air = new LineMesh(material, 400)
    this.air.mesh.renderOrder = 6
  }

  /** Draws new pieces and lets the lines of removed ones fade. */
  show(pieces: Piece[], measures: Measure[], now: number, near: { x: number; z: number } | null, instantly: boolean, extra: Line[] = []): void {
    const wanted = new Map<string, { lines: () => Line[]; x: number; z: number; keep: number }>()
    for (const piece of pieces) {
      const cover = isCover(piece)
      const key = [piece.id, piece.kind, piece.size, piece.x, piece.y, piece.turn, piece.seats, piece.cols, piece.rows, piece.open, piece.walls].join('/')
      wanted.set(key, { lines: () => pieceLines(piece, this.fine), x: piece.x, z: piece.y, keep: cover ? 0.75 : 0.22 })
    }
    for (const measure of measures) {
      const key = `measure/${measure.from}/${measure.to}`
      wanted.set(key, { lines: () => measureLines(measure, this.fine), x: measure.from[0], z: measure.from[1], keep: 0.9 })
    }
    if (extra.length) wanted.set(`extra/${JSON.stringify(extra[0])}/${extra.length}`, { lines: () => extra, x: 0, z: 0, keep: 1 })
    for (const [key, drawn] of this.drawn) {
      if (now - drawn.leaves > 1 || (instantly && !wanted.has(key))) this.drawn.delete(key)
      else if (!wanted.has(key) && drawn.leaves === NEVER) drawn.leaves = now
    }
    for (const [key, item] of wanted) {
      const known = this.drawn.get(key)
      if (known) {
        known.leaves = NEVER
        continue
      }
      const distance = near ? Math.hypot(item.x - near.x, item.z - near.z) : item.x + 60
      const wait = instantly ? -10 : Math.min(0.4, Math.max(0, distance / 260))
      this.drawn.set(key, { lines: item.lines(), begin: now + wait, stands: now + wait + 0.35, leaves: NEVER, keep: item.keep })
    }
    this.sheet.write([...this.drawn.values()])
  }

  /** The frame of every tent, and its stripes where the paper has not arrived yet. */
  showAir(cast: Cast, foldOf: (key: string) => number, ground: string): void {
    const lines: Line[] = cast.wires.map((wire): Line => [wire.from, wire.to, 0.09, 0.9 * Math.min(1, foldOf(postOf(wire.key)) * 3), 0, 0])
    for (const tent of cast.tents) lines.push(...frameLines(tent, foldOf(tent.key), foldOf(tent.key.replace('/roof', '/pole0')), ground))
    this.air.write([{ lines, begin: -10, stands: NEVER, leaves: NEVER, keep: 1 }])
  }
}

/** Wires appear together with the first post of their frame. */
const postOf = (wire: string) => `${wire.split('/')[0]}/0/light-post`

function pieceLines(piece: Piece, fine: number): Line[] {
  return parts(piece).flatMap((part) => {
    const [dx, dy] = turned(part.x, part.y, piece.turn)
    const shapes = SYMBOLS[part.code] ?? symbol(part.code)
    const wide = (piece.kind === 'tent' ? 1.15 : 1) * fine
    return shapes.flatMap((shape) => linesOf(shape, piece.x + dx, piece.y + dy, part.turn + piece.turn, part.length || 1, wide))
  })
}

function measureLines({ from, to }: Measure, fine: number): Line[] {
  const a: Point = [from[0], 0, from[1]]
  const b: Point = [to[0], 0, to[1]]
  const along = from[1] === to[1]
  const tick = (p: Point): Line => {
    // Architects end a measuring line with a short slanted stroke.
    const [dx, dz] = (along ? [0.55, 1.1] : [1.1, 0.55]).map((size) => size * fine) as [number, number]
    return [[p[0] - dx, 0, p[2] + dz], [p[0] + dx, 0, p[2] - dz], 0.26 * fine, 1, 0, 0.2]
  }
  return [[a, b, 0.21 * fine, 1, 0, 0.4], tick(a), tick(b)]
}

/** Eave, ridge, hips and stripes. The roof covers them while it moves from right to left. */
function frameLines(tent: Standing, open: number, poles: number, ground: string): Line[] {
  const [width, length, edge, ridge] = tent.tent!
  const [w, l] = [width / 2, length / 2]
  const r = l - w
  // The paper comes from the right, like in the shader of the roof.
  const at = (x: number, y: number, z: number): Point => {
    const [dx, dz] = turned(-x, z, (tent.turn * 180) / Math.PI)
    return [tent.x + dx, y, tent.z + dz]
  }
  const strength = Math.min(1, poles * 1.4)
  const whole = width + length
  const lead = open >= 1 ? whole + 9 : open * (whole + 6) - 6 * (1 - open) + 4.2
  const lines: Line[] = []
  const draw = (a: Point, b: Point, wide: number, strong: number) => lines.push([a, b, wide, strong * strength, 0, 0])
  for (const side of [-1, 1]) {
    for (let way = 0; way <= whole; way += FACET * 2) {
      if (way < lead) continue
      const stripe = way + FACET > whole ? whole : way
      const [x, z] = stripe < w ? [-l, stripe] : stripe < w + length ? [stripe - w - l, w] : [l, whole - stripe]
      const top = stripe < w ? -r : stripe < w + length ? ((stripe - w - l) * r) / l : r
      const isHip = Math.abs(Math.abs(x) - l) < 0.01 && Math.abs(z - w) < 0.01
      draw(at(x, edge, z * side), at(top, ridge, 0), isHip ? 0.32 : 0.19, isHip ? 1 : 0.85)
    }
    // The edge of the roof
    const from = Math.max(-l, Math.min(l, lead - w - l))
    if (lead < w + length) draw(at(from, edge, w * side), at(l, edge, w * side), 0.32, 1)
    if (lead < whole) draw(at(l, edge, w * side), at(l, edge, 0), 0.32, 1)
  }
  if (r && lead < w + length) draw(at(Math.max(-r, ((lead - w - l) * r) / l), ridge, 0), at(r, ridge, 0), 0.32, 1)
  // Ropes to the stakes
  if (ground !== 'asphalt' && ground !== 'concrete') {
    for (const [x, z] of [[-l, -w], [l, -w], [-l, w], [l, w]] as const) draw(at(x, edge - 0.2, z), at(x + Math.sign(x) * 4, 0.7, z + Math.sign(z) * 4), 0.07, 0.75)
  }
  return lines
}

export class LineMesh {
  readonly mesh: Mesh<InstancedBufferGeometry, RawShaderMaterial>
  private capacity = 0

  constructor(material: RawShaderMaterial, capacity: number) {
    const geometry = new InstancedBufferGeometry()
    geometry.setAttribute('position', new BufferAttribute(new Float32Array([-0.5, -0.5, 0, 0.5, -0.5, 0, 0.5, 0.5, 0, -0.5, -0.5, 0, 0.5, 0.5, 0, -0.5, 0.5, 0]), 3))
    this.mesh = new Mesh(geometry, material)
    this.mesh.frustumCulled = false
    this.mesh.renderOrder = 1
    this.grow(capacity)
  }

  private grow(capacity: number): void {
    const { geometry } = this.mesh
    geometry.dispose()
    for (const [name, size] of [['iFrom', 3], ['iTo', 3], ['iLook', 4], ['iWhen', 4]] as const) {
      geometry.setAttribute(name, new InstancedBufferAttribute(new Float32Array(capacity * size), size).setUsage(DynamicDrawUsage))
    }
    this.capacity = capacity
  }

  write(sets: Drawn[]): void {
    const count = sets.reduce((sum, set) => sum + set.lines.length, 0)
    if (count > this.capacity) this.grow(Math.ceil(count * 1.3))
    const { geometry } = this.mesh
    const [from, to, look, when] = ['iFrom', 'iTo', 'iLook', 'iWhen'].map((name) => geometry.getAttribute(name) as InstancedBufferAttribute) as [InstancedBufferAttribute, InstancedBufferAttribute, InstancedBufferAttribute, InstancedBufferAttribute]
    let i = 0
    for (const set of sets) {
      for (const [a, b, width, strength, dash, draw] of set.lines) {
        from.setXYZ(i, ...a)
        to.setXYZ(i, ...b)
        look.setXYZW(i, width, strength, dash, draw)
        when.setXYZW(i, set.begin, set.stands, set.leaves, set.keep)
        i++
      }
    }
    for (const attribute of [from, to, look, when]) attribute.needsUpdate = true
    geometry.instanceCount = count
    this.mesh.visible = count > 0
  }
}

