import { describe, expect, it } from 'vitest'

import measureCases from './measure-cases.json'
import { measuresOf } from './measures'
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

describe('measuring lines are the same as on the server', () => {
  it.each(measureCases.map((one, i) => [i, one] as const))('plan %i', (_, one) => {
    const mine = measuresOf(one.pieces as Piece[]).map(({ from, to, text, at }) => [...from, ...to, text, ...at])
    expect(mine.map((line) => line[4])).toEqual(one.measures.map((line) => line[4]))
    mine.forEach((line, i) => line.forEach((value, j) => { if (j !== 4) expect(value).toBeCloseTo(one.measures[i]![j] as number, 1) }))
  })
})
