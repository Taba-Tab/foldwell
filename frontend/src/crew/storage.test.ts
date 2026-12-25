import 'fake-indexeddb/auto'
import { beforeEach, expect, test } from 'vitest'

import type { CrewDay, Report } from './line'
import { forgetAll, keepDay, keepLine, readAll } from './storage'

const report = (seq: number, more: Partial<Report> = {}) => ({ key: `key-${seq}`, seq, kind: 'arrive', outcome: 'waiting', ...more }) as Report
const kept = { day: { today: '2027-06-25', trips: [] } as unknown as CrewDay, read: 1, demo: true }

beforeEach(forgetAll)

test('an empty phone', async () => {
  expect(await readAll()).toEqual({ kept: null, line: [] })
})

test('the day and the line are there again after the app was closed, in the right order', async () => {
  await keepDay(kept)
  await keepLine([report(2), report(1)], [])
  const again = await readAll()
  expect(again.kept).toEqual(kept)
  expect(again.line.map((one) => one.seq)).toEqual([1, 2])
})

test('a changed report replaces the old one, and a dropped one is gone', async () => {
  const before = [report(1), report(2), report(3)]
  await keepLine(before, [])
  await keepLine([before[0]!, report(2, { outcome: 'saved' })], before)
  expect((await readAll()).line.map((one) => [one.seq, one.outcome])).toEqual([[1, 'waiting'], [2, 'saved']])
})

test('signing out leaves nothing on the phone', async () => {
  await keepDay(kept)
  await keepLine([report(1)], [])
  await forgetAll()
  expect(await readAll()).toEqual({ kept: null, line: [] })
})

test('a photo comes back as it was', async () => {
  await keepLine([report(1, { picture: new Blob(['a picture'], { type: 'image/jpeg' }) })], [])
  const { picture } = (await readAll()).line[0]!
  expect(picture!.type).toBe('image/jpeg')
  expect(await picture!.text()).toBe('a picture')
})
