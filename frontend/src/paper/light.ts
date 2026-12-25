/** Colors and lights of day and evening. The blue of the sheet is the same value as in styles/tokens.css. */

import { Color, Vector3 } from 'three'

export type Mode = 'day' | 'evening'

const color = (hex: string) => new Color(hex)
/** Light is not limited to 1, so it is written as numbers. */
const light = (r: number, g: number, b: number, strength = 1) => new Color().setRGB(r * strength, g * strength, b * strength)

export interface Look {
  sheet: Color
  line: Color
  /** Strength of the fine grid, the strong grid and the drawn lines */
  grid: [number, number]
  /** Colors in the order of Tone in cut.ts */
  tones: Color[]
  main: Vector3
  mainColor: Color
  sky: Color
  rest: Color
  bounce: Color
  shadow: Color
  lamp: Color
  glow: number
  halo: number
}

const DAY: Look = {
  sheet: color('#1a35b8'),
  line: color('#ffffff'),
  grid: [0.022, 0.05],
  tones: ['#fffaf0', '#ffcf4d', '#f2482e', '#1b2a72', '#7fb5ff', '#d9a566', '#b9d2ff', '#20327f', '#fff', '#fff', '#fff', '#ffe9b0', '#ffe07a', '#b98a55', '#dfe6fb', '#fff'].map(color),
  main: new Vector3(-0.6, 0.75, 0.27).normalize(),
  mainColor: light(1, 0.93, 0.8, 0.98),
  sky: light(0.84, 0.92, 1.1, 0.33),
  rest: light(0.09, 0.09, 0.11),
  bounce: light(0.05, 0.08, 0.26),
  shadow: light(0.24, 0.26, 0.4),
  lamp: light(1, 0.75, 0.4),
  glow: 0,
  halo: 0,
}

const EVENING: Look = {
  sheet: color('#0d1650'),
  line: color('#c3d0ff'),
  grid: [0.014, 0.036],
  tones: ['#fff3dc', '#ffc23d', '#f2482e', '#16225f', '#4a72d8', '#cf9a5c', '#8fabee', '#24367f', '#fff', '#fff', '#fff', '#ffdf9a', '#fff0c0', '#a97b4b', '#c3cdf2', '#fff'].map(color),
  main: new Vector3(-0.5, 0.82, 0.27).normalize(),
  mainColor: light(0.17, 0.29, 1, 0.4),
  sky: light(0.16, 0.23, 0.78, 0.34),
  rest: light(0.07, 0.07, 0.13),
  bounce: light(0.02, 0.03, 0.12),
  shadow: light(0.5, 0.5, 0.62),
  lamp: light(1, 0.735, 0.38, 1.66),
  glow: 1.42,
  halo: 0.85,
}

export const LOOKS: Record<Mode, Look> = { day: DAY, evening: EVENING }

/** Skin, clothes and hair of the paper people. The places are used by scenery.ts. */
export const PEOPLE = [
  '#f6cfae', '#e0a77a', '#bd8154', '#8d5836', '#5e3b27',
  '#f2482e', '#1b2a72', '#ffcf4d', '#fffaf0', '#7fb5ff', '#2c9a72',
  '#2a1c18', '#80502c', '#e3dccf',
].map(color)
export const SKINS = 5
export const CLOTHES = 6
export const HAIR = 3
