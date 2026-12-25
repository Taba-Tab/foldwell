/** All materials share one set of values, so light and time are changed in one place. */

import {
  AddEquation, Color, CustomBlending, DataTexture, DoubleSide, GLSL3, LinearFilter, LinearMipmapLinearFilter, Matrix4, NoBlending, NormalBlending, OneFactor, RawShaderMaterial,
  RedFormat, RepeatWrapping, UnsignedByteType, Vector2, Vector3, Vector4, type IUniform, type Texture,
} from 'three'

import { PEOPLE } from './light'
import * as code from './shaders'

export type Values = Record<string, IUniform>

/** Paper fibers: soft noise in several sizes, the same on every visit. */
function grain(): DataTexture {
  const size = 256
  const cells = (n: number, seed: number) => {
    const values = Array.from({ length: n * n }, (_, i) => {
      const s = Math.sin((i + 1) * 127.1 + seed * 311.7) * 43758.5453
      return s - Math.floor(s)
    })
    return (x: number, y: number) => {
      const [fx, fy] = [(x / size) * n, (y / size) * n]
      const [ix, iy] = [Math.floor(fx), Math.floor(fy)]
      const [tx, ty] = [fx - ix, fy - iy].map((t) => t * t * (3 - 2 * t)) as [number, number]
      const at = (a: number, b: number) => values[(b % n) * n + (a % n)]!
      return (at(ix, iy) * (1 - tx) + at(ix + 1, iy) * tx) * (1 - ty) + (at(ix, iy + 1) * (1 - tx) + at(ix + 1, iy + 1) * tx) * ty
    }
  }
  const layers = [[8, 0.32], [24, 0.24], [64, 0.24], [128, 0.2]].map(([n, share], i) => [cells(n!, i), share!] as const)
  const data = new Uint8Array(size * size)
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) data[y * size + x] = 255 * layers.reduce((sum, [layer, share]) => sum + layer(x, y) * share, 0)
  const texture = new DataTexture(data, size, size, RedFormat, UnsignedByteType)
  texture.wrapS = texture.wrapT = RepeatWrapping
  texture.magFilter = LinearFilter
  texture.minFilter = LinearMipmapLinearFilter
  texture.generateMipmaps = true
  texture.anisotropy = 4
  texture.needsUpdate = true
  return texture
}

export function makeValues(): Values {
  const value = <T>(start: T): IUniform<T> => ({ value: start })
  return {
    uPass: value(0), uEvening: value(false), uTime: value(0), uScale: value(0.05), uTexel: value(1 / 4096),
    uSheet: value(new Color()), uLine: value(new Color()), uInk: value(new Color('#1b2a72')), uGrid: value(new Vector2()), uShadowTint: value(new Color()),
    uTones: value(Array.from({ length: 16 }, () => new Color())), uPeople: value(PEOPLE),
    uShadowA: value<Texture | null>(null), uShadowB: value<Texture | null>(null), uToA: value(new Matrix4()), uToB: value(new Matrix4()),
    uDirA: value(new Vector3(0, 1, 0)), uColorA: value(new Color()), uDirB: value(new Vector3(0, 1, 0)), uColorB: value(new Color()),
    uRest: value(new Color()), uBounce: value(new Color()), uGlow: value(0), uHalo: value(0), uEdge: value(new Vector4()), uSquare: value(5),
    uLamps: value(Array.from({ length: code.LAMPS }, () => new Vector4())), uLampColor: value(new Color()), uLampCount: value(0), uLampNow: value(new Vector4()),
    uGrain: value<Texture>(grain()), uWords: value<Texture | null>(null), uPicture: value<Texture | null>(null), uWeight: value(0),
  }
}

export function makeMaterials(uniforms: Values) {
  const make = (vertexShader: string, fragmentShader: string, more: object = {}) =>
    new RawShaderMaterial({ glslVersion: GLSL3, uniforms, vertexShader, fragmentShader, side: DoubleSide, blending: NoBlending, ...more })
  const clear = { transparent: true, depthWrite: false, blending: NormalBlending }
  return {
    paper: make(code.PIECE_VERTEX, code.PAPER_FRAGMENT),
    tent: make(code.TENT_VERTEX, code.PAPER_FRAGMENT, { defines: { TENT: 1 } }),
    paperDepth: make(code.PIECE_VERTEX, code.DEPTH_FRAGMENT),
    tentDepth: make(code.TENT_VERTEX, code.DEPTH_FRAGMENT),
    ground: make(code.GROUND_VERTEX, code.GROUND_FRAGMENT),
    line: make(code.LINE_VERTEX, code.LINE_FRAGMENT, clear),
    word: make(code.WORD_VERTEX, code.WORD_FRAGMENT, clear),
    halo: make(code.HALO_VERTEX, code.HALO_FRAGMENT, { ...clear, blending: CustomBlending, blendEquation: AddEquation, blendSrc: OneFactor, blendDst: OneFactor }),
    screen: make(code.SCREEN_VERTEX, code.SCREEN_FRAGMENT, { ...clear, depthTest: false }),
  }
}
export type Materials = ReturnType<typeof makeMaterials>
