/** Words on the sheet and the name on the truck. All of them are drawn once into one picture. */

import { BufferAttribute, CanvasTexture, InstancedBufferAttribute, InstancedBufferGeometry, LinearFilter, LinearMipmapLinearFilter, Mesh, type RawShaderMaterial, type IUniform } from 'three'

const SIZE = 1024
const LINE = 128
const FONTS = { plain: '650 92px "Hanken Grotesk Variable", sans-serif', name: '800 118px "Bricolage Grotesque Variable", sans-serif' }

export interface Word {
  text: string
  font: keyof typeof FONTS
  middle: [number, number, number]
  /** Direction of reading and direction of the top of the letters, both of length 1 */
  right: [number, number, number]
  up: [number, number, number]
  /** Height of the line in feet */
  height: number
  strength: number
  ink: 0 | 1
}

interface Place { x: number; y: number; w: number }

export class Words {
  readonly mesh: Mesh<InstancedBufferGeometry, RawShaderMaterial>
  private readonly canvas = document.createElement('canvas')
  private readonly texture: CanvasTexture
  private readonly places = new Map<string, Place>()
  private next = { x: 0, y: 0 }

  constructor(material: RawShaderMaterial, picture: IUniform) {
    this.canvas.width = this.canvas.height = SIZE
    this.texture = new CanvasTexture(this.canvas)
    this.texture.flipY = false
    this.texture.minFilter = LinearMipmapLinearFilter
    this.texture.magFilter = LinearFilter
    this.texture.anisotropy = 8
    picture.value = this.texture
    const geometry = new InstancedBufferGeometry()
    geometry.setAttribute('position', new BufferAttribute(new Float32Array([-0.5, -0.5, 0, 0.5, -0.5, 0, 0.5, 0.5, 0, -0.5, -0.5, 0, 0.5, 0.5, 0, -0.5, 0.5, 0]), 3))
    this.mesh = new Mesh(geometry, material)
    this.mesh.frustumCulled = false
    this.mesh.renderOrder = 3
  }

  /** The letters can only be painted when the fonts are there. */
  static async fonts(): Promise<void> {
    await Promise.all(Object.values(FONTS).map((font) => document.fonts.load(font, 'Foldwell 0123456789 ft')))
  }

  private place(word: Word): Place {
    const key = `${word.font}/${word.text}`
    const known = this.places.get(key)
    if (known) return known
    const pen = this.canvas.getContext('2d')!
    pen.font = FONTS[word.font]
    if (word.font === 'name') pen.fontStretch = 'condensed'
    const w = Math.min(SIZE, Math.ceil(pen.measureText(word.text).width) + 16)
    if (this.next.x + w > SIZE) this.next = { x: 0, y: this.next.y + LINE }
    if (this.next.y + LINE > SIZE) {
      // Full: start again. Only words that are visible now get painted.
      pen.clearRect(0, 0, SIZE, SIZE)
      this.places.clear()
      this.next = { x: 0, y: 0 }
    }
    const place = { ...this.next, w }
    pen.fillStyle = '#fff'
    pen.textBaseline = 'middle'
    pen.fillText(word.text, place.x + 8, place.y + LINE / 2 + 4)
    this.next.x += w
    this.places.set(key, place)
    this.texture.needsUpdate = true
    return place
  }

  write(words: Word[]): void {
    const { geometry } = this.mesh
    geometry.dispose()
    const add = (name: string, size: number, values: (word: Word, place: Place) => number[]) => {
      const all = words.flatMap((word) => values(word, this.place(word)))
      geometry.setAttribute(name, new InstancedBufferAttribute(new Float32Array(all), size))
    }
    for (const word of words) this.place(word)
    add('iMiddle', 3, (word) => word.middle)
    add('iRight', 3, (word, place) => word.right.map((n) => (n * word.height * place.w) / LINE))
    add('iUp', 3, (word) => word.up.map((n) => -n * word.height))
    add('iCut', 4, (_, place) => [place.x / SIZE, place.y / SIZE, place.w / SIZE, LINE / SIZE])
    add('iInk', 2, (word) => [word.strength, word.ink])
    geometry.instanceCount = words.length
    this.mesh.visible = words.length > 0
    this.shown = -1
  }

  /** Words in ink are printed on a piece, so they appear together with it. */
  printed(strength: number): void {
    const ink = this.mesh.geometry.getAttribute('iInk') as InstancedBufferAttribute | undefined
    if (!ink || strength === this.shown) return
    this.shown = strength
    for (let i = 0; i < ink.count; i++) if (ink.getY(i)) ink.setX(i, strength)
    ink.needsUpdate = true
  }
  private shown = -1

  dispose(): void {
    this.mesh.geometry.dispose()
    this.texture.dispose()
  }
}
