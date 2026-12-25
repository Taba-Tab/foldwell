import { describe, expect, test } from 'vitest'

import { type CrewDay, type CrewStop, type Kind, type Report, add, furthest, nextBatch, numbersOf, settle, stateOf, tidy, toSend, waiting } from './line'

const stop = { id: 7, state: 'planned', checked: {} } as unknown as CrewStop
let seq = 0
const report = (kind: Kind, more: Partial<Report> = {}): Report => {
  seq += 1
  return { key: `key-${seq}`, seq, member: 1, stop: 7, title: 'Garden wedding', kind, at: `2027-06-25T10:00:${String(seq % 60).padStart(2, '0')}Z`, revision: 1, ready: 0, tries: 0, outcome: 'waiting', message: '', ...more }
}
const day = (today: string, trips: [string, number][]): CrewDay =>
  ({ today, days: [], read_at: '', member: { id: 1, name: 'Dele' }, trips: trips.map(([on, id]) => ({ day: on, stops: [{ ...stop, id }] })) }) as unknown as CrewDay

describe('the step of a stop', () => {
  test('never goes back, whatever arrives later', () => {
    expect(furthest('arrived', 'loaded')).toBe('arrived')
    expect(furthest('loaded', 'arrived')).toBe('arrived')
    expect(furthest('cancelled', 'done')).toBe('cancelled')
    expect(stateOf(stop, [report('arrive'), report('loaded')])).toBe('arrived')
  })
  test('does not count what the office has refused, or another stop', () => {
    expect(stateOf(stop, [report('arrive', { outcome: 'refused' }), report('sign', { stop: 8 })])).toBe('planned')
  })
})

describe('counters', () => {
  test('many taps wait as one report', () => {
    let line = add([], report('check', { checked: { 'chair-folding': 8 } }))
    line = add(line, report('check', { checked: { 'chair-folding': 16 } }))
    line = add(line, report('check', { checked: { 'table-long-8': 4 } }))
    expect(line).toHaveLength(1)
    expect(line[0]!.checked).toEqual({ 'chair-folding': 16, 'table-long-8': 4 })
  })
  test('a report that was sent once never changes, because the server may know it already', () => {
    const line = add([report('check', { checked: { heater: 1 }, tries: 1 })], report('check', { checked: { heater: 2 } }))
    expect(line.map((one) => one.checked)).toEqual([{ heater: 1 }, { heater: 2 }])
  })
  test('the newest number wins, from the office or from this phone', () => {
    const known = { ...stop, checked: { check: { heater: { value: 5, at: '2027-06-25T11:00:00Z' }, fan: { value: 1, at: '2027-06-25T09:00:00Z' } } } } as CrewStop
    expect(numbersOf(known, [report('check', { checked: { heater: 3, fan: 2 } })], 'check')).toEqual({ heater: 5, fan: 2 })
  })
})

describe('sending', () => {
  test('in order, and nothing overtakes a report that can still be taken back', () => {
    const [one, two, three] = [report('loaded'), report('leave', { ready: 500 }), report('arrive')]
    expect(nextBatch([three, two, one], 1, 100)).toEqual([one])
    expect(nextBatch([three, two, one], 1, 500)).toEqual([one, two, three])
  })
  test('photos go alone', () => {
    const [one, photo, last] = [report('arrive'), report('photo'), report('work_done')]
    expect(nextBatch([one, photo, last], 1, 0)).toEqual([one])
    expect(nextBatch([photo, last], 1, 0)).toEqual([photo])
  })
  test('never more than fifty at once, and never the reports of a colleague', () => {
    const line = Array.from({ length: 70 }, () => report('problem'))
    expect(nextBatch(line, 1, 0)).toHaveLength(50)
    expect(nextBatch(line, 2, 0)).toEqual([])
  })
  test('the answer of the office stands beside each report', () => {
    const [one, two] = [report('arrive'), report('sign', { name: 'Maya' })]
    const line = settle([one, two], [{ key: one.key, outcome: 'conflict', message: 'The office has changed this event.' }])
    expect(line.map((entry) => entry.outcome)).toEqual(['conflict', 'waiting'])
    expect(waiting(line, 1)).toEqual([two])
  })
  test('only what belongs to the kind of report is sent', () => {
    expect(toSend(report('sign', { key: 'k', at: 'now', name: 'Maya', text: 'not for the office' }))).toEqual({ key: 'k', stop_id: 7, kind: 'sign', at: 'now', revision: 1, name: 'Maya', signature: [] })
  })
})

describe('tidying up', () => {
  test('old trips leave the phone, but unsent work stays', () => {
    const [saved, unsent] = [report('sign', { stop: 1, outcome: 'saved' }), report('sign', { stop: 1 })]
    const clean = tidy(day('2027-06-27', [['2027-06-24', 1], ['2027-06-26', 2], ['2027-06-27', 3]]), [saved, unsent], '2027-06-27')
    expect(clean.day!.trips.map((trip) => trip.day)).toEqual(['2027-06-26', '2027-06-27'])
    expect(clean.line).toEqual([unsent])
  })
  test('after a day without trips nothing about customers is left', () => {
    expect(tidy(day('2027-06-20', [['2027-06-20', 1]]), [], '2027-06-27').day).toBeNull()
  })
})
