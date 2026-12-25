/** Items that the owner has added have no drawing of their own. The plan says how they look. */

import { describe, expect, it } from 'vitest'

import { bounds, boxSize, footprint, reach, symbol } from './parts'
import { complete, dressed } from './types'

const single = (size: string) => complete({ id: 'a', kind: 'single', size, x: 10, y: 20 })

describe('items of the owner', () => {
  it('draws a box with its real size', () => {
    expect(boxSize('box:3x4.5x2')).toEqual([3, 4.5, 2])
    expect(reach('box:3x4.5x2')).toEqual([-1.5, -2.25, 1.5, 2.25])
    expect(bounds(single('box:3x4.5x2'))).toEqual([8.5, 17.75, 11.5, 22.25])
  })

  it('never fails for something that it does not know', () => {
    expect(footprint(single('something-new'))).toEqual([2, 2])
    expect(symbol('box:x')).toHaveLength(2)
  })

  it('borrows the drawing of a known item, also at a table', () => {
    const models = { 'velvet-chair': 'chair-chiavari', 'fire-pit': 'box:3x3x1.5' }
    const [pit, table, chair] = dressed([single('fire-pit'), complete({ id: 't', kind: 'round-table', x: 0, y: 0, chair: 'velvet-chair' }), single('chair-resin')], models)
    expect(pit!.size).toBe('box:3x3x1.5')
    expect(table!.chair).toBe('chair-chiavari')
    expect(chair!.size).toBe('chair-resin')
  })

  it('leaves a plan alone that has only known items', () => {
    const pieces = [single('heater')]
    expect(dressed(pieces, {})).toEqual(pieces)
    expect(dressed(pieces, undefined)).toEqual(pieces)
  })

  it('knows the real ground of small and long things', () => {
    expect(footprint(single('light-post'))).toEqual([2, 2])
    expect(footprint(single('access-ramp'))).toEqual([3, 12])
    expect(footprint(single('sofa'))[0]).toBe(6)
  })
})
