/** All standing paper pieces. Every kind is one instanced mesh, so 300 chairs cost one draw call. */

import { DynamicDrawUsage, Group, InstancedBufferAttribute, type InstancedBufferGeometry, Mesh, type RawShaderMaterial } from 'three'

import type { Standing } from './cast'
import { chance } from './cast'
import { geometryOf } from './kits'
import type { Materials } from './materials'

/** Seconds. The whole event stands after at most 1.5 seconds. */
const RISE = 0.62
const SINK = 0.34
const SLIDE = 0.55
const SWEEP = 0.95
const LONGEST_WAIT = 0.52

interface Actor extends Standing {
  seed: number
  fold: number
  from: number
  to: number
  begin: number
  lasts: number
  /** Where it stood before it began to slide */
  old: [x: number, z: number, turn: number, lift: number] | null
  slides: number
  /** What it does after it has folded down, only used by the greeting */
  again: number | null
}

interface Kit {
  mesh: Mesh<InstancedBufferGeometry, RawShaderMaterial>
  actors: Actor[]
  capacity: number
  isTent: boolean
}

export class Crowd {
  readonly group = new Group()
  private readonly kits = new Map<string, Kit>()
  private readonly actors = new Map<string, Actor>()
  private changed = new Set<string>()
  /** How far roofs are open, 0 to 1. At about a half they show the drawing and the paper at once. */
  roof = 1

  constructor(private readonly materials: Pick<Materials, 'paper' | 'tent' | 'paperDepth' | 'tentDepth'>) {}

  /** Shadow maps need another shader on the same shapes. */
  forShadows(on: boolean): void {
    const { paper, tent, paperDepth, tentDepth } = this.materials
    for (const kit of this.kits.values()) kit.mesh.material = kit.isTent ? (on ? tentDepth : tent) : on ? paperDepth : paper
  }

  /** Shows another set of pieces. Everything with the same key stays, slides or changes; the rest unfolds or folds down. */
  show(next: Standing[], now: number, near: { x: number; z: number } | null, instantly: boolean): void {
    const keys = new Set(next.map((item) => item.key))
    const far = near ? 90 : 130
    for (const actor of this.actors.values()) {
      if (keys.has(actor.key) || actor.to === 0) continue
      this.aim(actor, 0, now, actor.tent ? SWEEP * 0.6 : SINK)
      if (instantly) actor.fold = 0
    }
    for (const item of next) {
      const known = this.actors.get(item.key)
      const goal = item.tent ? this.roof : 1
      if (!known) {
        const distance = near ? Math.hypot(item.x - near.x, item.z - near.z) : Math.max(0, item.x - next[0]!.x + 60)
        const wait = Math.min(LONGEST_WAIT, (distance / far) * LONGEST_WAIT) * (item.tent ? 0.3 : 0.85) + (item.late ?? 0) * 0.6
        const actor: Actor = { ...item, seed: chance(item.key), fold: 0, from: 0, to: goal, begin: now + wait, lasts: item.tent ? SWEEP : RISE, old: null, slides: 0, again: null }
        if (instantly) actor.fold = actor.from = goal
        this.actors.set(item.key, actor)
        this.kit(item.code).actors.push(actor)
      } else {
        const moved = Math.abs(known.x - item.x) + Math.abs(known.z - item.z) + Math.abs(known.turn - item.turn) + Math.abs(known.lift - item.lift) > 0.01
        if (moved) {
          known.old = instantly ? null : this.placeOf(known, now)
          known.slides = now
        }
        Object.assign(known, item)
        if (known.to !== goal) this.aim(known, goal, now, item.tent ? SWEEP : RISE)
        if (instantly) known.fold = goal
      }
      this.changed.add(item.code)
    }
  }

  wave(now: number): void {
    const left = Math.min(...[...this.actors.values()].map((actor) => actor.x))
    for (const actor of this.actors.values()) {
      if (actor.to === 0) continue
      const wait = Math.min(LONGEST_WAIT, ((actor.x - left) / 110) * LONGEST_WAIT)
      const goal = actor.to
      this.aim(actor, 0, now + (actor.tent ? 0.05 : wait), actor.tent ? SINK * 1.3 : SINK)
      actor.again = goal
    }
  }

  setRoof(value: number, now: number, instantly: boolean): void {
    this.roof = value
    for (const actor of this.actors.values()) {
      if (!actor.tent || actor.to === 0) continue
      this.aim(actor, value, now, instantly ? 0 : SWEEP * Math.max(0.15, Math.abs(value - actor.fold)))
      if (instantly) actor.fold = value
    }
  }

  private aim(actor: Actor, goal: number, now: number, lasts: number): void {
    Object.assign(actor, { from: actor.fold, to: goal, begin: now, lasts, again: null })
    this.changed.add(actor.code)
  }

  private placeOf(actor: Actor, now: number): [number, number, number, number] {
    if (!actor.old) return [actor.x, actor.z, actor.turn, actor.lift]
    const t = Math.min(1, Math.max(0, (now - actor.slides) / SLIDE))
    const eased = 1 - (1 - t) ** 3
    if (t >= 1) actor.old = null
    const [x, z, turn, lift] = actor.old ?? [actor.x, actor.z, actor.turn, actor.lift]
    return [x + (actor.x - x) * eased, z + (actor.z - z) * eased, turn + (actor.turn - turn) * eased, lift + (actor.lift - lift) * eased]
  }

  /** Moves everything on by one frame. Returns true as long as something still moves. */
  step(now: number): boolean {
    let moving = false
    for (const [code, kit] of this.kits) {
      let active = this.changed.has(code)
      for (let i = kit.actors.length - 1; i >= 0; i--) {
        const actor = kit.actors[i]!
        if (actor.fold !== actor.to) {
          const t = actor.lasts ? Math.min(1, Math.max(0, (now - actor.begin) / actor.lasts)) : 1
          // Roofs start slowly and stop softly, small pieces get their spring in the shader.
          const eased = actor.tent ? t * t * (3 - 2 * t) : t
          actor.fold = t >= 1 ? actor.to : actor.from + (actor.to - actor.from) * eased
          active = true
          if (t >= 1 && actor.again !== null) {
            this.aim(actor, actor.again, now, actor.tent ? SWEEP : RISE)
            actor.again = null
            moving = true
          }
        }
        if (actor.old) active = true
        if (actor.fold === 0 && actor.to === 0) {
          this.actors.delete(actor.key)
          kit.actors.splice(i, 1)
        }
      }
      if (!active) continue
      this.write(kit, now)
      this.changed.delete(code)
      moving ||= kit.actors.some((actor) => actor.fold !== actor.to || actor.old)
    }
    return moving
  }

  /** Open part of a roof, for the lines of the part that is still a drawing. */
  foldOf(key: string): number {
    return this.actors.get(key)?.fold ?? 0
  }

  /** Builds shapes before they are needed, so that the first use does not cost a frame. */
  prepare(code: string): void {
    this.kit(code)
  }

  private kit(code: string): Kit {
    const known = this.kits.get(code)
    if (known) return known
    const isTent = code.startsWith('tent-')
    const mesh = new Mesh(geometryOf(code), isTent ? this.materials.tent : this.materials.paper)
    mesh.frustumCulled = false
    const kit: Kit = { mesh, actors: [], capacity: 0, isTent }
    this.grow(kit, isTent ? 3 : 32)
    this.kits.set(code, kit)
    this.group.add(mesh)
    return kit
  }

  private grow(kit: Kit, capacity: number): void {
    const names = kit.isTent ? ['iPlace', 'iState', 'iTent'] : ['iPlace', 'iState']
    for (const name of names) kit.mesh.geometry.setAttribute(name, new InstancedBufferAttribute(new Float32Array(capacity * 4), 4).setUsage(DynamicDrawUsage))
    kit.mesh.geometry.setAttribute('iTint', new InstancedBufferAttribute(new Float32Array(capacity * 3), 3).setUsage(DynamicDrawUsage))
    kit.mesh.geometry.instanceCount = 0
    kit.capacity = capacity
  }

  private write(kit: Kit, now: number): void {
    const count = kit.actors.length
    if (count > kit.capacity) {
      // Three keeps a copy of old buffers on the graphics card until the geometry is thrown away.
      kit.mesh.geometry.dispose()
      this.grow(kit, Math.ceil(count * 1.4))
    }
    const { geometry } = kit.mesh
    const [place, state, tint] = ['iPlace', 'iState', 'iTint'].map((name) => geometry.getAttribute(name) as InstancedBufferAttribute) as [InstancedBufferAttribute, InstancedBufferAttribute, InstancedBufferAttribute]
    kit.actors.forEach((actor, i) => {
      const [x, z, turn, lift] = this.placeOf(actor, now)
      place.setXYZW(i, x, z, turn, lift)
      state.setXYZW(i, actor.fold, actor.seed, actor.stretch ?? 0, actor.variant ?? 0)
      tint.setXYZ(i, ...(actor.tint ?? [0, 0, 0]))
      if (kit.isTent) (geometry.getAttribute('iTent') as InstancedBufferAttribute).setXYZW(i, ...actor.tent!)
    })
    for (const attribute of Object.values(geometry.attributes)) if (attribute instanceof InstancedBufferAttribute) attribute.needsUpdate = true
    geometry.instanceCount = count
    kit.mesh.visible = count > 0
  }

  dispose(): void {
    for (const kit of this.kits.values()) kit.mesh.geometry.dispose()
  }
}
