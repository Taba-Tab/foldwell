import { describe, expect, it } from 'vitest'
import { parts } from './parts'
import cases from './parts-cases.json'
import type { Piece } from './types'

describe('pieces are taken apart exactly like on the server', () => {
  it.each(cases.map((one) => [`${one.piece.kind} ${one.piece.id}`, one] as const))('%s', (_, one) => {
    const mine = parts(one.piece as Piece)
    expect(mine.map((part) => part.code)).toEqual(one.parts.map((part) => part[0]))
    mine.forEach((part, i) => {
      const [, x, y, turn, lift, length] = one.parts[i] as [string, number, number, number, number, number]
      expect(part.x).toBeCloseTo(x, 1)
      expect(part.y).toBeCloseTo(y, 1)
      expect(((part.turn - turn + 540) % 360) - 180).toBeCloseTo(0, 0)
      expect(part.lift).toBeCloseTo(lift, 1)
      expect(part.length).toBeCloseTo(length, 1)
    })
  })
})
