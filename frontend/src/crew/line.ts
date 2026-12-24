/**
 * The line of reports on the phone. Pure functions without browser or network, so every rule can be tested.
 *
 * Each report gets its own number here. It waits in the line, is sent in order, and stays visible with the answer of the
 * office. The server accepts each number once, so sending the whole line twice changes nothing.
 */

import type { SignatureLines } from '@/components/Signature'
import type { PlanDocument } from '@/plan/types'

// ---------------------------------------------------------------- one day, as backend/app/services/crew.py sends it

export interface CountedBack { back: number; damaged: number }
type Numbers<T> = Record<string, { value: T; at: string }>
export interface CrewItem { code: string; name: string; count: number; packs: number[]; words: string }
export interface CrewStop {
  id: number; kind: 'delivery' | 'pickup'; day: string; window: [number, number]; is_exact: boolean; arrive: number | null; state: string; state_words: string; revision: number
  number: number; title: string; guests: number; customer: string; phone: string; address: string; place: string; notes: string[]; ground: string; set_up_furniture: boolean
  volume: number; weight: number; document: PlanDocument; checked: { check?: Numbers<number>; count?: Numbers<CountedBack> }; signed_by: string
  items: CrewItem[]; photos: { id: number; purpose: string; key: string }[]
}
export interface CrewTrip { id: number; truck: string; day: string; start: number; crew: string[]; stops: CrewStop[] }
export interface CrewDay { member: { id: number; name: string }; today: string; days: string[]; trips: CrewTrip[]; read_at: string }

// ---------------------------------------------------------------- one report

export type Kind = 'check' | 'loaded' | 'leave' | 'arrive' | 'work_done' | 'count' | 'sign' | 'nobody' | 'problem' | 'photo'
export type Outcome = 'waiting' | 'saved' | 'known' | 'conflict' | 'refused'

export interface Report {
  key: string
  /** The place in the line */
  seq: number
  member: number
  stop: number
  title: string
  kind: Kind
  at: string
  revision: number
  /** Not sent before this moment of the phone's clock, so a step can be taken back for a few seconds */
  ready: number
  tries: number
  outcome: Outcome
  message: string
  checked?: Record<string, number>
  counted?: Record<string, CountedBack>
  name?: string
  signature?: SignatureLines
  problem?: string
  text?: string
  purpose?: string
  picture?: Blob
}

export type Details = Partial<Pick<Report, 'checked' | 'counted' | 'name' | 'signature' | 'problem' | 'text' | 'purpose' | 'picture'>>

const STEPS = ['planned', 'loaded', 'on_the_way', 'arrived', 'work_done', 'done']
const STEP_OF: Partial<Record<Kind, string>> = { loaded: 'loaded', leave: 'on_the_way', arrive: 'arrived', work_done: 'work_done', sign: 'done', nobody: 'done' }
const MOST_AT_ONCE = 50

/** A stop never goes back, on the phone as on the server. */
export const furthest = (now: string, reported: string) => (now !== 'cancelled' && STEPS.indexOf(reported) > STEPS.indexOf(now) ? reported : now)

const of = (stop: CrewStop, line: Report[]) => line.filter((report) => report.stop === stop.id && report.outcome !== 'refused')

/** Where a stop stands: what the office knows, and everything this phone has added to it. */
export const stateOf = (stop: CrewStop, line: Report[]) => of(stop, line).reduce((state, { kind }) => furthest(state, STEP_OF[kind] ?? 'planned'), stop.state)

/** The counters of a stop. The newest number of each item counts. */
export function numbersOf<K extends 'check' | 'count'>(stop: CrewStop, line: Report[], kind: K): Record<string, K extends 'check' ? number : CountedBack> {
  const newest: Numbers<unknown> = { ...stop.checked[kind] }
  for (const report of of(stop, line)) {
    if (report.kind !== kind) continue
    for (const [code, value] of Object.entries((kind === 'check' ? report.checked : report.counted) ?? {})) {
      if ((newest[code]?.at ?? '') <= report.at) newest[code] = { value, at: report.at }
    }
  }
  return Object.fromEntries(Object.entries(newest).map(([code, { value }]) => [code, value])) as never
}

/**
 * Adds a report at the end. Counters that wait and were never sent are updated instead: 40 taps on a list are one report.
 * As soon as a report has been sent once, it never changes again, because the server may already know its number.
 */
export function add(line: Report[], report: Report): Report[] {
  const numbers = report.kind === 'check' ? 'checked' : report.kind === 'count' ? 'counted' : null
  const last = numbers && line.findLast((one) => one.stop === report.stop && one.kind === report.kind)
  if (!numbers || !last || last.outcome !== 'waiting' || last.tries) return [...line, report]
  return line.map((one) => (one === last ? { ...one, at: report.at, ready: report.ready, [numbers]: { ...one[numbers], ...report[numbers] } } : one))
}

export const waiting = (line: Report[], member: number) => line.filter((report) => report.outcome === 'waiting' && report.member === member).sort((a, b) => a.seq - b.seq)

/** What goes out next: one photo, or all reports up to the next photo. Nothing overtakes a report that is not ready yet. */
export function nextBatch(line: Report[], member: number, now: number): Report[] {
  const queue = waiting(line, member)
  const end = queue.findIndex((report) => report.ready > now)
  const ready = end < 0 ? queue : queue.slice(0, end)
  if (ready[0]?.kind === 'photo') return ready.slice(0, 1)
  const photo = ready.findIndex((report) => report.kind === 'photo')
  return ready.slice(0, Math.min(MOST_AT_ONCE, photo < 0 ? ready.length : photo))
}

export interface Result { key: string; outcome: Outcome; message?: string }

/** Writes the answers of the office beside the reports. */
export function settle(line: Report[], results: Result[]): Report[] {
  const answers = new Map(results.map((result) => [result.key, result]))
  return line.map((report) => {
    const answer = answers.get(report.key)
    return answer ? { ...report, outcome: answer.outcome, message: answer.message ?? '' } : report
  })
}

/** The form that POST /api/crew/actions expects. */
export function toSend({ key, stop, kind, at, revision, checked, counted, name, signature, problem, text }: Report): object {
  const parts: Partial<Record<Kind, object>> = { check: { checked }, count: { counted }, sign: { name, signature: signature ?? [] }, nobody: { text: text ?? '' }, problem: { problem: problem ?? 'problem', text: text ?? '' } }
  return { key, stop_id: stop, kind, at, revision, ...parts[kind] }
}

/** Trips before yesterday leave the phone, and with them everything that has reached the office. What still waits stays. */
export function tidy(day: CrewDay | null, line: Report[], today: string): { day: CrewDay | null; line: Report[] } {
  const yesterday = new Date(Date.parse(`${today}T00:00:00Z`) - 86_400_000).toISOString().slice(0, 10)
  const trips = day?.trips.filter((trip) => trip.day >= yesterday) ?? []
  const stops = new Set(trips.flatMap((trip) => trip.stops.map((stop) => stop.id)))
  const isOver = !day || (!trips.length && today > day.today)
  return { day: isOver ? null : { ...day, trips }, line: line.filter((report) => report.outcome === 'waiting' || report.outcome === 'refused' || stops.has(report.stop)) }
}
