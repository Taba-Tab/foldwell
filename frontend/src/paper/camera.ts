/** A long lens that looks from the front left. It finds a place for the event between headline and title block by itself. */

import { PerspectiveCamera, Vector3 } from 'three'

export interface Box { x: number; y: number; w: number; h: number }
/** The free part of the canvas: a box, and places inside of it where text stands. All in CSS pixels. */
export interface Room { box: Box; keepOut?: Box[] }
export interface View { turn: number; tilt: number; zoom: number; panX: number; panY: number }

/**
 * From the front left, about 33 degrees above the ground. From here an event runs from the lower left to the upper right,
 * so the two free corners are the ones of the headline and of the title block.
 */
export const FIRST_VIEW: View = { turn: -24, tilt: 33.5, zoom: 1, panX: 0, panY: 0 }
const LIMITS = { turn: [-200, 150], tilt: [16, 82], zoom: [0.7, 4.5] } as const
const RAD = Math.PI / 180
/** Free pixels between a piece and a text */
const GAP = 12

/** A piece as a box in feet. The camera only needs to know how much room it takes. */
export interface Block { left: number; right: number; back: number; front: number; top: number }
type Rect = [left: number, top: number, right: number, bottom: number]

/** Tries sizes and places, like somebody who moves a photo around on a page until nothing covers the text. */
export function settle(pieces: Rect[], { box, keepOut = [] }: Room, width: number, height: number): { scale: number; x: number; y: number } {
  const all = pieces.reduce<Rect>((sum, [l, t, r, b]) => [Math.min(sum[0], l), Math.min(sum[1], t), Math.max(sum[2], r), Math.max(sum[3], b)], [Infinity, Infinity, -Infinity, -Infinity])
  const [boxLeft, boxTop] = [box.x - width / 2, box.y - height / 2]
  const texts = keepOut.map(({ x, y, w, h }): Rect => [x - width / 2 - GAP, y - height / 2 - GAP, x + w - width / 2 + GAP, y + h - height / 2 + GAP])
  const largest = Math.min(box.w / Math.max(1, all[2] - all[0]), box.h / Math.max(1, all[3] - all[1]))
  const at = (scale: number): { x: number; y: number } | null => {
    const slack = [box.w - (all[2] - all[0]) * scale, box.h - (all[3] - all[1]) * scale] as const
    const start = [boxLeft - all[0] * scale, boxTop - all[1] * scale] as const
    const steps = texts.length ? 24 : 0
    let best: { x: number; y: number } | null = null
    let least = Infinity
    for (let i = 0; i <= steps; i++) {
      for (let j = 0; j <= steps; j++) {
        const [u, v] = steps ? [i / steps, j / steps] : [0.5, 0.5]
        const [x, y] = [start[0] + slack[0] * u, start[1] + slack[1] * v]
        const away = Math.abs(u - 0.5) + Math.abs(v - 0.5)
        if (away >= least) continue
        if (texts.some((text) => pieces.some(([l, t, r, b]) => l * scale + x < text[2] && r * scale + x > text[0] && t * scale + y < text[3] && b * scale + y > text[1]))) continue
        least = away
        best = { x, y }
      }
    }
    return best
  }
  let found = at(largest)
  let scale = largest
  if (!found) {
    let [low, high] = [largest * 0.3, largest]
    scale = low
    for (let i = 0; i < 9; i++) {
      const half = (low + high) / 2
      const place = at(half)
      if (place) [found, scale, low] = [place, half, half]
      else high = half
    }
  }
  const { x, y } = found ?? { x: boxLeft + box.w / 2 - ((all[0] + all[2]) / 2) * scale, y: boxTop + box.h / 2 - ((all[1] + all[3]) / 2) * scale }
  return { scale, x: -x, y: -y }
}

interface Pose { distance: number; x: number; y: number; middle: Vector3 }

export class Lens {
  readonly camera = new PerspectiveCamera(16, 1, 20, 4000)
  view: View = { ...FIRST_VIEW }
  private now: (Pose & View) | null = null
  private goal: Pose = { distance: 300, x: 0, y: 0, middle: new Vector3() }
  private width = 1
  private height = 1

  /** Finds the largest size at which every piece is inside of the room and none lies behind a text. */
  fit(pieces: Block[], room: Room, width: number, height: number): void {
    this.width = width
    this.height = height
    const middle = new Vector3()
    for (const { left, right, back, front } of pieces) middle.add(new Vector3((left + right) / 2, 0, (back + front) / 2).divideScalar(pieces.length))
    const pose = { distance: 320, x: 0, y: 0, middle }
    // The lens has perspective, so size and place are found in a few rounds.
    for (let round = 0; round < 4; round++) {
      this.place({ ...pose, x: 0, y: 0 }, this.view, 1)
      const found = settle(pieces.map((piece) => this.seen(piece)), room, width, height)
      pose.distance /= found.scale
      pose.x = found.x
      pose.y = found.y
    }
    this.goal = pose
  }

  /** The part of the canvas that a piece will cover at the end of the movement, in pixels from the upper left corner */
  cover(piece: Block): Box {
    this.place(this.goal, this.view, this.view.zoom)
    const [left, top, right, bottom] = this.seen(piece)
    return { x: left + this.width / 2, y: top + this.height / 2, w: right - left, h: bottom - top }
  }

  /** The part of the picture that a piece covers, measured from the middle of the canvas */
  private seen({ left, right, back, front, top }: Block): Rect {
    const at = new Vector3()
    const seen: Rect = [Infinity, Infinity, -Infinity, -Infinity]
    for (const x of [left, right]) {
      for (const z of [back, front]) {
        for (const y of [0, top]) {
          at.set(x, y, z).project(this.camera)
          const [px, py] = [at.x * 0.5 * this.width, -at.y * 0.5 * this.height]
          seen[0] = Math.min(seen[0], px)
          seen[1] = Math.min(seen[1], py)
          seen[2] = Math.max(seen[2], px)
          seen[3] = Math.max(seen[3], py)
        }
      }
    }
    return seen
  }

  change(by: Partial<View>): void {
    const clamp = (name: 'turn' | 'tilt' | 'zoom', value: number) => Math.min(LIMITS[name][1], Math.max(LIMITS[name][0], value))
    this.view = {
      turn: clamp('turn', this.view.turn + (by.turn ?? 0)),
      tilt: clamp('tilt', this.view.tilt + (by.tilt ?? 0)),
      zoom: clamp('zoom', this.view.zoom * (by.zoom ?? 1)),
      panX: this.view.panX + (by.panX ?? 0),
      panY: this.view.panY + (by.panY ?? 0),
    }
  }

  /** Glides towards the goal. Returns true while it still moves. */
  step(seconds: number, instantly = false): boolean {
    const goal = { ...this.goal, ...this.view }
    if (!this.now || instantly) this.now = { ...goal, middle: goal.middle.clone() }
    const share = instantly ? 1 : 1 - Math.exp(-seconds * 7)
    let rest = 0
    for (const name of ['distance', 'x', 'y', 'turn', 'tilt', 'zoom', 'panX', 'panY'] as const) {
      const difference = goal[name] - this.now[name]
      this.now[name] += difference * share
      rest += Math.abs(difference) * (name === 'zoom' ? 100 : 1)
    }
    rest += this.now.middle.distanceTo(goal.middle)
    this.now.middle.lerp(goal.middle, share)
    if (rest < 0.12) Object.assign(this.now, goal, { middle: goal.middle.clone() })
    this.place(this.now, this.now, this.now.zoom)
    return rest >= 0.12
  }

  private place(pose: Pose, view: Pick<View, 'turn' | 'tilt' | 'panX' | 'panY'>, zoom: number): void {
    const { camera } = this
    const [turn, tilt] = [view.turn * RAD, view.tilt * RAD]
    camera.position.set(Math.sin(turn) * Math.cos(tilt), Math.sin(tilt), Math.cos(turn) * Math.cos(tilt)).multiplyScalar(pose.distance).add(pose.middle)
    camera.up.set(0, 1, 0)
    camera.lookAt(pose.middle)
    camera.aspect = this.width / this.height
    camera.near = Math.min(20, pose.distance * 0.3)
    camera.zoom = zoom
    this.shift = { x: pose.x * zoom + view.panX, y: pose.y * zoom + view.panY }
    this.jitter(0, 0)
    camera.updateMatrixWorld()
  }

  private shift = { x: 0, y: 0 }

  /** Moves the picture by a part of a pixel, to add up pictures with smooth edges. */
  jitter(dx: number, dy: number): void {
    this.camera.setViewOffset(this.width, this.height, this.shift.x + dx, this.shift.y + dy, this.width, this.height)
  }

  /** Feet per pixel in the middle of the event */
  get scale(): number {
    const pose = this.now ?? { ...this.goal, zoom: 1 }
    return (2 * pose.distance * Math.tan((this.camera.fov * RAD) / 2)) / this.height / pose.zoom
  }
}
