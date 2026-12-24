import { describe, expect, it } from 'vitest'

import type { Lane } from '@/api/proof'

import { place, rowsOf, ticks } from './timeline'

const lane = (who: string, start: number): Lane => ({ who, start, end: start + 5, words: 'x', tone: 'won' })

describe('the drawing of a run', () => {
  it('has a scale with round times that never passes the end', () => {
    for (const end of [1, 7, 71, 456, 2304, 30_000]) {
      const times = ticks(end, 8)
      expect(times[0]).toBe(0)
      expect(times.length).toBeLessThanOrEqual(9)
      expect(times.at(-1)).toBeLessThanOrEqual(end)
    }
    expect(ticks(2304, 8)).toEqual([0, 500, 1000, 1500, 2000])
  })

  it('puts all requests of one person on one row', () => {
    const rows = rowsOf([lane('Customer 1', 0), lane('Customer 2', 0), lane('Customer 1', 9)])
    expect(rows.map((row) => [row.who, row.lanes.length])).toEqual([['Customer 1', 2], ['Customer 2', 1]])
  })

  it('writes words behind a bar, else inside, else before it, else not at all', () => {
    expect(place(50, { x: 10, width: 20 }, 0, 200)).toEqual({ x: 38, anchor: 'start', inside: false })
    expect(place(50, { x: 10, width: 180 }, 0, 200)).toEqual({ x: 182, anchor: 'end', inside: true })
    expect(place(50, { x: 150, width: 40 }, 0, 200)).toEqual({ x: 142, anchor: 'end', inside: false })
    expect(place(250, { x: 150, width: 40 }, 0, 200)).toBeNull()
    expect(place(50, { x: 10, width: 180 }, 0, 200, true)).toBeNull()
  })
})
