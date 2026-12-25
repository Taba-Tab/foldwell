import { describe, expect, it } from 'vitest'

import { niceTicks } from './ticks'

describe('the numbers on an axis', () => {
  it('are round and leave room for the highest value', () => {
    expect(niceTicks(0, 152_986)).toEqual([0, 50_000, 100_000, 150_000, 200_000])
    expect(niceTicks(0, 97)).toEqual([0, 20, 40, 60, 80, 100])
    expect(niceTicks(0, 1100)).toEqual([0, 250, 500, 750, 1000, 1250])
  })

  it('reach below zero when a month was negative', () => {
    expect(niceTicks(-1200, 3000)).toEqual([-2000, -1000, 0, 1000, 2000, 3000])
    expect(niceTicks(-900, -100)).toEqual([-1000, -800, -600, -400, -200, 0])
  })

  it('exist for a company without any money yet', () => expect(niceTicks(0, 0)).toEqual([0, 1]))

  it('never miss a value, whatever it is', () => {
    for (let value = 1; value < 5e6; value = value * 1.7 + 3) {
      const ticks = niceTicks(-value / 3, value)
      expect(ticks[0]).toBeLessThanOrEqual(-value / 3)
      expect(ticks.at(-1)).toBeGreaterThanOrEqual(value)
      expect(ticks.length).toBeLessThanOrEqual(8)
      expect(ticks).toContain(0)
    }
  })
})
