/**
 * The stage of the paper model: one canvas, one camera, two shadow maps.
 *
 * While something moves, every picture is drawn directly and fast. When everything stands still, many pictures with
 * slightly different places of sun and sky are added up. Shadows get soft and edges smooth, and then drawing stops.
 */

import {
  BufferAttribute, BufferGeometry, DepthFormat, DepthTexture, Group, HalfFloatType, InstancedBufferAttribute, InstancedBufferGeometry, LessEqualCompare, LinearFilter, Matrix4, Mesh,
  NearestFilter, NoToneMapping, OrthographicCamera, PerspectiveCamera, Scene, UnsignedIntType, Vector3, WebGLRenderer, WebGLRenderTarget, type Camera, type Color, type Vector4,
} from 'three'

import { type Measure, measuresOf } from '@/plan/measures'
import { TENTS, extent } from '@/plan/parts'
import type { Ground, Piece } from '@/plan/types'

import { type Block, FIRST_VIEW, Lens, type Room, type View } from './camera'
import { type Cast, type Lamp, type Scenery, type Standing, castOf } from './cast'
import { Crowd } from './crowd'
import { LOOKS, type Mode } from './light'
import { Drawing, type Line } from './lines'
import { type Materials, type Values, makeMaterials, makeValues } from './materials'
import { TRUCK_NAME } from './pieces/around'
import { heights } from './pieces/tent'
import { LAMPS } from './shaders'
import { type Word, Words } from './words'

export interface StageOptions {
  mode: Mode
  /** How far the roofs are open while everything rests: 0.55 shows paper and drawing at once. */
  roof?: number
  /** No folding and no gliding, for people who asked their device for less movement. */
  calm?: boolean
  scenery?: Partial<Omit<Scenery, 'ground'>>
  /** The part of the canvas in which the event has to fit, and the texts that it must not cover. */
  room?: (width: number, height: number) => Room
  view?: Partial<View>
  /** Pictures that are added up when everything stands still. */
  samples?: number
  /** Pixels at the upper and lower edge of the canvas in which the grid fades out, so that no border is visible on the page. */
  edge?: number
  /** The same for the left and the right edge */
  sides?: number
  onStill?: () => void
  onLost?: () => void
}

export interface Show {
  ground?: Ground
  near?: { x: number; y: number } | null
  instantly?: boolean
  yard?: { width: number; depth: number; x: number; y: number } | null
  close?: CloseUp | null
}

/** A picture of single pieces, made by frontend/tools/pictures.ts. A chair needs finer lines than a whole wedding. */
export interface CloseUp {
  /** Paper that is not part of a plan: somebody who shows the scale, or a thing that stands on a table */
  also: Standing[]
  lamps: Lamp[]
  /** Height of the pieces by their id, so that the camera shows a heater up to its hat */
  tall: Record<string, number>
  /** The room that everything else takes */
  blocks: Block[]
  measures?: Measure[]
  /** Size of lines and numbers, 1 is the size for a whole event */
  fine: number
  /** Feet between two lines of the grid */
  square: number
}

const now = () => performance.now() / 1000
/** Evenly spread numbers for the places of sun and sky */
const spread = (i: number, base: number) => {
  let [f, r] = [1, 0]
  for (let n = i + 1; n > 0; n = Math.floor(n / base)) {
    f /= base
    r += f * (n % base)
  }
  return r
}

export class Stage {
  readonly lens = new Lens()
  private readonly renderer: WebGLRenderer
  private readonly scene = new Scene()
  private readonly values: Values = makeValues()
  private readonly materials: Materials
  private readonly crowd: Crowd
  private readonly drawing: Drawing
  private readonly words: Words
  private readonly flat = new Group()
  private readonly halo: Mesh<InstancedBufferGeometry>
  private readonly screen: Mesh
  private readonly mapA: WebGLRenderTarget
  private readonly mapB: WebGLRenderTarget
  private readonly sun = new OrthographicCamera()
  private readonly sky = new OrthographicCamera()
  private readonly lampCamera = new PerspectiveCamera(156, 1, 0.8, 160)
  private sample: WebGLRenderTarget | null = null
  private sum: WebGLRenderTarget | null = null
  private pieces: Piece[] = []
  private measures: Measure[] = []
  private cast: Cast = { standing: [], lamps: [], wires: [], tents: [] }
  private scenery: Scenery
  private width = 0
  private height = 0
  private added = 0
  private linesUntil = 0
  private fade = 0
  private last = 0
  private request = 0
  private isVisible = true
  private readonly samples: number
  private yard: Show['yard'] = null
  private close: CloseUp | null = null
  private readonly watchers: { disconnect: () => void }[] = []
  private middle = new Vector3()
  private radius = 60

  constructor(readonly canvas: HTMLCanvasElement, private readonly options: StageOptions) {
    const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'high-performance', stencil: false })
    this.renderer = renderer
    renderer.toneMapping = NoToneMapping
    renderer.autoClear = true
    renderer.info.autoReset = false
    // Asking for problems of a shader makes the browser wait for it. During development that is fine.
    renderer.debug.checkShaderErrors = import.meta.env.DEV
    const small = Math.min(window.innerWidth, window.innerHeight) < 600 || renderer.capabilities.maxTextureSize < 8192
    this.samples = options.samples ?? (small ? 40 : 96)
    const size = small ? 2048 : 4096
    this.mapA = shadowMap(size)
    this.mapB = shadowMap(size / 2)
    this.values.uShadowA!.value = this.mapA.depthTexture
    this.values.uShadowB!.value = this.mapB.depthTexture
    this.values.uTexel!.value = 1 / size
    this.materials = makeMaterials(this.values)
    this.crowd = new Crowd(this.materials)
    this.crowd.roof = options.roof ?? 1
    this.drawing = new Drawing(this.materials.line)
    this.words = new Words(this.materials.word, this.values.uWords!)
    this.halo = this.makeHalo()
    this.screen = new Mesh(plane(1), this.materials.screen)
    this.screen.frustumCulled = false
    const ground = new Mesh(floor(), this.materials.ground)
    ground.frustumCulled = false
    this.flat.add(ground, this.drawing.sheet.mesh, this.drawing.air.mesh, this.words.mesh, this.halo)
    this.scene.add(this.flat, this.crowd.group)
    this.scenery = { trees: true, people: true, truck: true, ...options.scenery, ground: 'grass' }
    this.lens.view = { ...FIRST_VIEW, ...options.view }
    this.setMode(options.mode)
    canvas.addEventListener('webglcontextlost', this.lost)
    const seen = new IntersectionObserver(([entry]) => { this.isVisible = entry!.isIntersecting; this.wake() })
    seen.observe(canvas)
    const sized = new ResizeObserver(() => this.resize())
    sized.observe(canvas)
    this.watchers.push(seen, sized)
    document.addEventListener('visibilitychange', this.wake)
  }

  private readonly lost = (event: Event) => {
    event.preventDefault()
    cancelAnimationFrame(this.request)
    this.options.onLost?.()
  }

  // -------------------------------------------------------------- what is shown

  show(pieces: Piece[], { ground = 'grass', near = null, instantly = false, yard = null, close = null }: Show = {}): void {
    const moment = now()
    const still = instantly || Boolean(this.options.calm)
    const isFirst = this.pieces.length === 0
    this.pieces = pieces
    this.hasShadows = false
    this.yard = yard
    this.close = close
    this.scenery.ground = ground
    this.cast = castOf(pieces, this.scenery)
    this.cast.standing.push(...(close?.also ?? []))
    this.cast.lamps.push(...(close?.lamps ?? []))
    this.drawing.fine = close?.fine ?? 1
    this.values.uSquare!.value = close?.square ?? 5
    this.frameEvent()
    this.clearTexts()
    const place = near ? { x: near.x, z: near.y } : null
    this.measures = close?.measures ?? measuresOf(pieces, this.hidden(), HIDES)
    this.drawing.show(pieces, this.measures, moment, place, still, yard ? yardLines(yard) : [])
    this.crowd.show(this.cast.standing, moment + (still ? 0 : isFirst ? 0.35 : 0.12), place, still)
    this.writeWords()
    this.writeLamps()
    this.writeHalo()
    if (still) this.lens.step(1, true)
    this.linesUntil = moment + 1.6
    this.restart()
  }

  setMode(mode: Mode): void {
    const look = LOOKS[mode]
    const { values } = this
    const copy = (name: string, value: Color) => (values[name]!.value as Color).copy(value)
    values.uEvening!.value = mode === 'evening'
    copy('uSheet', look.sheet)
    copy('uLine', look.line)
    copy('uShadowTint', look.shadow)
    copy('uColorA', look.mainColor)
    copy('uColorB', look.sky)
    copy('uRest', look.rest)
    copy('uBounce', look.bounce)
    copy('uLampColor', look.lamp)
    values.uGrid!.value.set(...look.grid)
    values.uGlow!.value = look.glow
    values.uHalo!.value = look.halo
    ;(values.uTones!.value as Color[]).forEach((tone, i) => tone.copy(look.tones[i]!))
    this.mode = mode
    this.hasShadows = false
    this.writeLamps()
    this.restart()
  }
  private mode: Mode = 'day'

  /** A greeting: everything folds down and up again, one piece after the other from left to right. */
  wave(): void {
    if (this.options.calm) return
    this.crowd.wave(now())
    this.linesUntil = now() + 1.6
    this.restart()
  }

  setRoof(open: number, instantly = false): void {
    this.crowd.setRoof(open, now(), instantly || Boolean(this.options.calm))
    this.hasShadows = false
    this.restart()
  }

  /** Turns and zooms the model. Values are added to the current view. */
  look(by: Partial<View>): void {
    this.lens.change(by)
    this.writeWords()
    this.restart()
  }

  lookFrom(view: Partial<View>): void {
    this.lens.view = { ...FIRST_VIEW, ...this.options.view, ...view }
    this.writeWords()
    this.frameEvent()
    this.hasShadows = false
    this.restart()
  }

  // -------------------------------------------------------------- light, words and frame

  private writeLamps(): void {
    const evening = this.mode === 'evening'
    const lamps = evening ? [...this.cast.lamps].sort((a, b) => b.power - a.power).slice(0, LAMPS) : []
    lamps.forEach((lamp, i) => (this.values.uLamps!.value as Vector4[])[i]!.set(lamp.x, lamp.y, lamp.z, lamp.power))
    this.values.uLampCount!.value = lamps.length
    this.halo.visible = evening && this.halo.geometry.instanceCount > 0
  }

  private makeHalo(): Mesh<InstancedBufferGeometry> {
    const geometry = new InstancedBufferGeometry()
    geometry.setAttribute('position', plane(1).getAttribute('position'))
    geometry.instanceCount = 0
    const mesh = new Mesh(geometry, this.materials.halo)
    mesh.frustumCulled = false
    mesh.renderOrder = 9
    return mesh
  }

  private writeHalo(): void {
    const bulbs = this.cast.standing.filter((item) => item.code === 'bulb')
    const all = bulbs.flatMap((item) => [item.x, item.lift + 0.02, item.z, 2.7])
    this.halo.geometry.dispose()
    this.halo.geometry.setAttribute('iBulb', new InstancedBufferAttribute(new Float32Array(all), 4))
    this.halo.geometry.instanceCount = bulbs.length
    this.halo.visible = this.mode === 'evening' && bulbs.length > 0
  }

  private writeWords(): void {
    const words: Word[] = this.measures.map((measure): Word => {
      const along = measure.from[1] === measure.to[1]
      const [x, z] = measure.at
      // Numbers can be read from the side where the visitor stands.
      const turn = (this.lens.view.turn * Math.PI) / 180
      const way = along ? (Math.cos(turn) < 0 ? -1 : 1) : Math.sin(turn) < 0 ? 1 : -1
      return {
        text: measure.text, font: 'plain', height: 3.9 * this.drawing.fine, strength: 1, ink: 0, middle: [x, 0.06, z], right: along ? [way, 0, 0] : [0, 0, way],
        up: along ? [0, 0, -way] : [way, 0, 0],
      }
    })
    const truck = this.cast.standing.find((item) => item.code === 'truck')
    if (truck) {
      const [c, s] = [Math.cos(truck.turn), Math.sin(truck.turn)]
      const { x, y, z } = TRUCK_NAME
      words.push({ text: 'Foldwell', font: 'name', height: 4.6, strength: 1, ink: 1, middle: [truck.x + x * c - z * s, y, truck.z + x * s + z * c], right: [c, 0, s], up: [0, 1, 0] })
    }
    this.words.write(words)
  }

  /** Places on the sheet that nobody sees: behind the truck and behind a roof. */
  private hidden(): [number, number, number, number][] {
    const hidden = this.pieces.filter((piece) => piece.kind === 'tent').map((piece) => extent([piece])).map(([l, t, r]): [number, number, number, number] => [l + (r - l) * 0.12, t - 34, r + 14, t])
    const truck = this.cast.standing.find((item) => item.code === 'truck')
    // From the front left the truck hides what is behind it on the right.
    if (truck) hidden.push([truck.x - 7, truck.z - 18, truck.x + 24, truck.z - 4], [truck.x - 13, truck.z - 5, truck.x + 20, truck.z + 5])
    for (const { code, x, z } of this.cast.standing) if (code === 'stake' || code === 'weight') hidden.push([x - 1, z - 1, x + 1, z + 1])
    return hidden
  }

  /** Trees only decorate. One that would stand behind a text is left out. */
  private clearTexts(): void {
    const texts = this.width ? this.options.room?.(this.width, this.height).keepOut : null
    if (!texts?.length) return
    this.cast.standing = this.cast.standing.filter((item) => {
      if (item.code !== 'trees') return true
      const { x, y, w, h } = this.lens.cover({ left: item.x - 4.5, right: item.x + 4.5, back: item.z - 1, front: item.z + 1, top: item.variant === 3 ? 27 : 19 })
      return !texts.some((text) => x < text.x + text.w && x + w > text.x && y < text.y + text.h && y + h > text.y)
    })
  }

  private frameEvent(): void {
    if (!this.width || !this.pieces.length) return
    const { width, height } = this
    const blocks = [...this.pieces.flatMap((piece) => blocksOf(piece, this.close?.tall[piece.id])), ...(this.close?.blocks ?? [])]
    const truck = this.cast.standing.find((item) => item.code === 'truck')
    if (truck) blocks.push({ left: truck.x - 15, right: truck.x + 22, back: truck.z - 4.5, front: truck.z + 4.5, top: 10 })
    this.lens.fit(blocks, this.options.room?.(width, height) ?? { box: { x: width * 0.06, y: height * 0.08, w: width * 0.88, h: height * 0.84 } }, width, height)
    const [left, back, right, front] = extent(this.pieces)
    this.middle.set((left + right) / 2, 0, (back + front) / 2 + (truck ? 6 : 0))
    this.radius = Math.hypot(right - left + 40, front - back + 56) / 2
  }

  resize(): void {
    const { clientWidth, clientHeight } = this.canvas
    if (!clientWidth || !clientHeight || (clientWidth === this.width && clientHeight === this.height)) return
    this.width = clientWidth
    this.height = clientHeight
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    this.renderer.setSize(clientWidth, clientHeight, false)
    const ratio = this.renderer.getPixelRatio()
    this.values.uEdge!.value.set((this.options.edge ?? 0) * ratio, clientHeight * ratio, (this.options.sides ?? 0) * ratio, clientWidth * ratio)
    this.sample?.dispose()
    this.sum?.dispose()
    this.sample = this.sum = null
    if (this.pieces.length) this.show(this.pieces, { ground: this.scenery.ground, yard: this.yard, close: this.close, instantly: true })
    this.restart()
  }

  // -------------------------------------------------------------- drawing

  private restart(): void {
    this.added = 0
    this.fade = 0
    this.canvas.dataset.paper = 'moving'
    this.wake()
  }

  private readonly wake = () => {
    if (this.request || !this.isVisible || document.hidden || !this.width) return
    this.last = now()
    this.request = requestAnimationFrame(this.frame)
  }

  private readonly frame = () => {
    this.request = 0
    if (!this.isVisible || document.hidden) return
    const moment = now()
    const seconds = Math.min(0.1, moment - this.last)
    this.last = moment
    this.values.uTime!.value = moment
    this.renderer.info.reset()
    const glides = this.lens.step(seconds, Boolean(this.options.calm))
    const folds = this.crowd.step(moment)
    if (glides || folds || moment < this.linesUntil) {
      this.follow()
      this.added = 0
      this.fade = 0
      this.live(folds)
    } else if (this.added < this.samples || this.fade < 1) {
      if (!this.added) this.follow()
      const started = performance.now()
      do this.add()
      while (this.added < this.samples && performance.now() - started < 7)
      this.fade = Math.min(1, this.added / Math.min(24, this.samples))
      if (this.fade < 1) this.live()
      this.reveal(this.fade)
    } else {
      this.canvas.dataset.paper = 'still'
      this.options.onStill?.()
      return
    }
    this.request = requestAnimationFrame(this.frame)
  }

  /** Lines in the air and printed words belong to pieces and move together with them. */
  private follow(): void {
    this.drawing.showAir(this.cast, (key) => this.crowd.foldOf(key), this.scenery.ground)
    this.words.printed(Math.max(0, this.crowd.foldOf('truck') - 0.8) * 5)
  }

  /** Draws and adds up everything at once. Used by the tools that make pictures. */
  finish(): void {
    const moment = now() + 60
    this.values.uTime!.value = moment
    this.lens.step(1, true)
    this.crowd.step(moment)
    this.follow()
    this.added = 0
    while (this.added < this.samples) this.add()
    this.reveal(1)
  }

  private shadow(camera: Camera, map: WebGLRenderTarget, goal: Matrix4): void {
    this.flat.visible = false
    this.crowd.forShadows(true)
    this.renderer.setRenderTarget(map)
    this.renderer.render(this.scene, camera)
    this.crowd.forShadows(false)
    this.flat.visible = true
    goal.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse)
  }

  /** A light without a place, that covers the whole event. */
  private aim(camera: OrthographicCamera, direction: Vector3): void {
    const r = this.radius
    Object.assign(camera, { left: -r, right: r, top: r, bottom: -r, near: 1, far: 620 })
    camera.position.copy(this.middle).addScaledVector(direction, 300)
    camera.up.set(0, Math.abs(direction.y) > 0.98 ? 0 : 1, Math.abs(direction.y) > 0.98 ? 1 : 0)
    camera.lookAt(this.middle)
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld()
  }

  private calls = 0
  /** Both shadow maps fit to the pieces as they stand now. They do not depend on the camera, so turning can use them again. */
  private hasShadows = false

  private live(folds = false): void {
    const { values, renderer } = this
    const before = renderer.info.render.calls
    const look = LOOKS[this.mode]
    values.uDirA!.value.copy(look.main)
    values.uScale!.value = this.lens.scale
    this.lens.jitter(0, 0)
    if (folds || !this.hasShadows) {
      this.aim(this.sun, look.main)
      this.shadow(this.sun, this.mapA, values.uToA!.value)
      this.aim(this.sky, UP)
      this.shadow(this.sky, this.mapB, values.uToB!.value)
    }
    // The last step of a fold is written after the picture that was still moving.
    this.hasShadows = !folds
    values.uPass!.value = 0
    renderer.setRenderTarget(null)
    renderer.render(this.scene, this.lens.camera)
    this.calls = renderer.info.render.calls - before
  }

  /** One more picture with its own place of the sun, of the sky and of one lamp. */
  private add(): void {
    const { values, renderer } = this
    const [sample, sum] = this.targets()
    this.hasShadows = false
    const i = this.added
    const [a, b, c, d] = [spread(i, 2), spread(i, 3), spread(i, 5), spread(i, 7)]
    const evening = this.mode === 'evening'
    const main = LOOKS[this.mode].main
    // The sun is a small disc, the evening sky a wide one.
    this.aim(this.sun, evening ? wide(main, a, b) : soften(main, a, b, 0.034))
    values.uDirA!.value.copy(this.sun.position).sub(this.middle).normalize()
    this.shadow(this.sun, this.mapA, values.uToA!.value)
    const lamps = values.uLampCount!.value as number
    if (evening && lamps) {
      const lamp = (values.uLamps!.value as Vector4[])[i % lamps]!
      const camera = this.lampCamera
      const swing = (n: number) => (n - 0.5) * 1.5
      camera.position.set(lamp.x + swing(c), lamp.y + swing(a) * 0.4, lamp.z + swing(d))
      camera.up.set(0, 0, 1)
      camera.lookAt(camera.position.x, 0, camera.position.z)
      camera.updateMatrixWorld()
      values.uLampNow!.value.set(camera.position.x, camera.position.y, camera.position.z, lamp.w)
      this.shadow(camera, this.mapB, values.uToB!.value)
    } else {
      this.aim(this.sky, dome(c, d))
      values.uDirB!.value.copy(this.sky.position).sub(this.middle).normalize()
      this.shadow(this.sky, this.mapB, values.uToB!.value)
    }
    values.uPass!.value = 2
    values.uScale!.value = this.lens.scale
    this.lens.jitter(b - 0.5, d - 0.5)
    renderer.setRenderTarget(sample)
    renderer.render(this.scene, this.lens.camera)
    values.uPicture!.value = sample.texture
    values.uWeight!.value = 1 / (i + 1)
    renderer.autoClear = false
    renderer.setRenderTarget(sum)
    renderer.render(this.screen, this.sky)
    renderer.autoClear = true
    this.added++
  }

  private reveal(share: number): void {
    const { values, renderer } = this
    values.uPicture!.value = this.sum!.texture
    values.uWeight!.value = -share
    renderer.autoClear = false
    renderer.setRenderTarget(null)
    renderer.render(this.screen, this.sky)
    renderer.autoClear = true
  }

  private targets(): [WebGLRenderTarget, WebGLRenderTarget] {
    if (!this.sample || !this.sum) {
      const ratio = this.renderer.getPixelRatio()
      const size = [Math.floor(this.width * ratio), Math.floor(this.height * ratio)] as const
      const plain = { type: HalfFloatType, minFilter: NearestFilter, magFilter: NearestFilter, generateMipmaps: false }
      this.sample = new WebGLRenderTarget(...size, plain)
      this.sum = new WebGLRenderTarget(...size, { ...plain, depthBuffer: false })
    }
    return [this.sample, this.sum]
  }

  // -------------------------------------------------------------- around it

  /** Builds shapes and shaders while the page is idle. */
  prepare(codes: string[]): void {
    const wait = window.requestIdleCallback ?? ((work: IdleRequestCallback) => window.setTimeout(() => work({ didTimeout: true, timeRemaining: () => 8 }), 60))
    const next = () => {
      const code = codes.shift()
      if (!code) return
      this.crowd.prepare(code)
      wait(next)
    }
    wait(next)
  }

  /** Draw calls of the last moving picture, with both shadow maps */
  get drawCalls(): number {
    return this.calls
  }

  get graphicsCard(): string {
    const gl = this.renderer.getContext()
    const names = gl.getExtension('WEBGL_debug_renderer_info')
    return names ? String(gl.getParameter(names.UNMASKED_RENDERER_WEBGL)) : 'unknown'
  }

  dispose(): void {
    cancelAnimationFrame(this.request)
    for (const watcher of this.watchers) watcher.disconnect()
    document.removeEventListener('visibilitychange', this.wake)
    this.canvas.removeEventListener('webglcontextlost', this.lost)
    this.crowd.dispose()
    this.words.dispose()
    this.renderer.dispose()
  }
}

const UP = new Vector3(0, 1, 0)
/** So many feet of the sheet are hidden behind a table. */
const HIDES = 4.5

/** The room that a piece takes. A tent is described by its edge and its ridge, because its corners are low. */
function blocksOf(piece: Piece, tall = 0): Block[] {
  const [left, back, right, front] = extent([piece])
  if (piece.kind !== 'tent') return [{ left, back, right, front, top: tall || (piece.kind === 'light-frame' ? 11 : piece.kind === 'stage' ? 10 : 4) }]
  const [edge, ridge] = heights(TENTS[piece.size]![0])
  const inset = Math.min(right - left, front - back) / 2
  return [{ left, back, right, front, top: edge }, { left: left + inset, right: right - inset, back: back + inset, front: front - inset, top: ridge + 5 }]
}

function shadowMap(size: number): WebGLRenderTarget {
  const depth = new DepthTexture(size, size, UnsignedIntType)
  depth.format = DepthFormat
  depth.compareFunction = LessEqualCompare
  depth.minFilter = depth.magFilter = LinearFilter
  return new WebGLRenderTarget(size, size, { depthTexture: depth, generateMipmaps: false })
}

function plane(size: number): BufferGeometry {
  const s = size / 2
  return new BufferGeometry().setAttribute('position', new BufferAttribute(new Float32Array([-s, -s, 0, s, -s, 0, s, s, 0, -s, -s, 0, s, s, 0, -s, s, 0]), 3))
}

function floor(): BufferGeometry {
  const s = 2600
  return new BufferGeometry().setAttribute('position', new BufferAttribute(new Float32Array([-s, 0, -s, s, 0, -s, s, 0, s, -s, 0, -s, s, 0, s, -s, 0, s]), 3))
}

/** A direction inside of a narrow cone around another one. */
function soften(main: Vector3, a: number, b: number, width: number): Vector3 {
  const side = new Vector3(0, 1, 0).cross(main).normalize()
  const up = new Vector3().crossVectors(main, side)
  const [r, angle] = [Math.sqrt(a) * width, b * 2 * Math.PI]
  return main.clone().addScaledVector(side, Math.cos(angle) * r).addScaledVector(up, Math.sin(angle) * r).normalize()
}

/** Every part of the sky, with more light from above. */
function dome(a: number, b: number): Vector3 {
  const [r, angle] = [Math.sqrt(a) * 0.985, b * 2 * Math.PI]
  return new Vector3(Math.cos(angle) * r, Math.sqrt(1 - r * r), Math.sin(angle) * r)
}

/** The evening sky: mostly from the direction of the last light. */
const wide = (main: Vector3, a: number, b: number) => dome(a * 0.72, b).lerp(main, 0.45).normalize()

function yardLines({ width, depth, x, y }: { width: number; depth: number; x: number; y: number }): Line[] {
  const [l, r, t, b] = [x - width / 2, x + width / 2, y - depth / 2, y + depth / 2]
  const at = (px: number, py: number): [number, number, number] => [px, 0, py]
  return ([[at(l, t), at(r, t)], [at(r, t), at(r, b)], [at(r, b), at(l, b)], [at(l, b), at(l, t)]] as const).map(([a, c]): Line => [a, c, 0.24, 0.9, 3.2, 0.5])
}
