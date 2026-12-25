/**
 * The phone of one crew member: what it knows, what waits in its line, and when it talks to the office.
 *
 * Everything is stored on the phone first and sent afterwards. It sends when the app is open and the connection works.
 * Background Sync is not used, because iPhones do not have it.
 */

import { useSyncExternalStore } from 'react'

import { ApiError, OFFLINE, get, post, setCsrf } from '@/api/client'
import type { Session } from '@/api/orders'

import { type CrewDay, type CrewStop, type Details, type Kind, type Report, type Result, add, nextBatch, settle, tidy, toSend, waiting } from './line'
import { type StoredDay, forgetAll, keepDay, keepLine, readAll } from './storage'

/** So many milliseconds a step can be taken back before it is sent */
export const TAKE_BACK = 4_000
/** Counters are sent when the hand rests for a moment */
const REST = 1_200
const LOOK_AGAIN = 45_000
/** Signed out without a signal: the server hears about it as soon as it can be reached */
const LATER = 'crew-sign-out-later'
const STEPS = new Set<Kind>(['loaded', 'leave', 'arrive', 'work_done'])

export interface PhoneState {
  status: 'starting' | 'ready' | 'signed-out' | 'empty'
  day: CrewDay | null
  line: Report[]
  demo: boolean
  /** The switch of the demo: all requests of this view fail, as in a place without a signal */
  isBlocked: boolean
  /** Did the last request reach the office? */
  isReached: boolean
  isSending: boolean
  /** The storage of the browser does not work, for example because it is full */
  isForgetful: boolean
  signedInAs: string
}

class Phone {
  state: PhoneState = { status: 'starting', day: null, line: [], demo: false, isBlocked: sessionStorage.getItem('no-signal') === '1', isReached: true, isSending: false, isForgetful: false, signedInAs: '' }
  private readonly listeners = new Set<() => void>()
  private read = 0
  private timer = 0
  private failures = 0
  private writing: Promise<unknown> = Promise.resolve()

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => { this.listeners.delete(listener) }
  }
  snapshot = () => this.state

  private set(change: Partial<PhoneState>): void {
    this.state = { ...this.state, ...change }
    for (const listener of this.listeners) listener()
  }

  /** One write after the other. If the phone cannot store anything, the screen says so and the app goes on. */
  private store(work: () => Promise<unknown>): Promise<unknown> {
    this.writing = this.writing.then(work).catch(() => this.set({ isForgetful: true }))
    return this.writing
  }

  private setLine(line: Report[]): Promise<unknown> {
    const before = this.state.line
    this.set({ line })
    return this.store(() => keepLine(line, before))
  }

  /** The time of the company. It stays right when the clock of the phone is wrong, and when a demo copy lives on another day. */
  now(): Date {
    return new Date(this.state.day ? Date.parse(this.state.day.read_at) + Date.now() - this.read : Date.now())
  }
  today(): string {
    return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Los_Angeles' }).format(this.now())
  }

  // -------------------------------------------------------------- starting and reading

  async start(): Promise<void> {
    addEventListener('online', () => void this.talk())
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') void this.talk() })
    setInterval(() => { if (document.visibilityState === 'visible') void this.talk() }, LOOK_AGAIN)
    try {
      const { kept, line } = await readAll()
      if (kept) this.use(kept, line)
      else this.set({ line })
    } catch {
      this.set({ isForgetful: true })
    }
    void navigator.storage?.persist?.()
    await this.talk()
  }

  private use(kept: StoredDay, line: Report[]): void {
    this.read = kept.read
    this.set({ day: kept.day, demo: kept.demo })
    const clean = tidy(kept.day, line, this.today())
    this.set({ day: clean.day, line, status: clean.day ? 'ready' : this.state.status })
    if (clean.day?.trips.length !== kept.day.trips.length) void this.store(() => keepDay(clean.day && { ...kept, day: clean.day }))
    if (clean.line.length !== line.length) void this.setLine(clean.line)
  }

  /** Who is signed in, then the whole line, then the newest day. Safe to call at any time. */
  async talk(): Promise<void> {
    if (this.state.isSending) return
    clearTimeout(this.timer)
    this.set({ isSending: true })
    try {
      const session = await this.ask(() => get<Session>('/session'))
      setCsrf(session.csrf)
      if (localStorage.getItem(LATER)) {
        await this.ask(() => post('/session/logout'))
        localStorage.removeItem(LATER)
        this.set({ status: 'signed-out', demo: session.demo, signedInAs: '', isReached: true })
        return
      }
      if (session.role !== 'crew') {
        this.set({ status: 'signed-out', demo: session.demo, signedInAs: session.role === 'visitor' ? '' : session.name, isReached: true })
        return
      }
      await this.sendLine()
      const day = await this.ask(() => get<CrewDay>('/crew/day'))
      const kept = { day, read: Date.now(), demo: session.demo }
      this.failures = 0
      this.use(kept, this.state.line)
      this.set({ status: 'ready', isReached: true })
      await this.store(() => keepDay(kept))
    } catch (error) {
      this.failures += 1
      if (!(error instanceof ApiError)) throw error
      this.set({ isReached: error.status !== 0 && error.status < 500, status: this.state.day ? 'ready' : this.state.status === 'starting' ? 'empty' : this.state.status })
    } finally {
      this.set({ isSending: false })
      this.plan()
    }
  }

  private async ask<T>(request: () => Promise<T>): Promise<T> {
    if (this.state.isBlocked || !navigator.onLine) throw new ApiError(0, OFFLINE)
    return request()
  }

  /** The next try: as soon as something is ready, or a little later after each failure. */
  private plan(): void {
    clearTimeout(this.timer)
    const [first] = waiting(this.state.line, this.state.day?.member.id ?? 0)
    if (!first || this.state.isBlocked || this.state.isSending || this.state.status === 'signed-out') return
    const pause = this.failures ? Math.min(30_000, 1_000 * 2 ** this.failures) : 0
    this.timer = window.setTimeout(() => void this.talk(), Math.max(pause, first.ready - Date.now(), 0))
  }

  private async sendLine(): Promise<void> {
    const next = () => nextBatch(this.state.line, this.state.day?.member.id ?? 0, Date.now())
    for (let batch = next(); batch.length; batch = next()) {
      const keys = new Set(batch.map((report) => report.key))
      await this.setLine(this.state.line.map((report) => (keys.has(report.key) ? { ...report, tries: report.tries + 1 } : report)))
      await this.setLine(settle(this.state.line, await this.deliver(batch)))
    }
  }

  private async deliver(batch: Report[]): Promise<Result[]> {
    try {
      const [first] = batch
      if (first?.kind === 'photo') return [await this.ask(() => post<Result>('/crew/photos', photoForm(first)))]
      return (await this.ask(() => post<{ results: Result[] }>('/crew/actions', { reports: batch.map(toSend) }))).results
    } catch (error) {
      // No answer, too many requests or a problem of the server: everything stays in the line.
      if (!(error instanceof ApiError) || error.status === 0 || error.status === 429 || error.status >= 500 || error.status === 401 || error.status === 403) throw error
      if (batch.length === 1) return [{ key: batch[0]!.key, outcome: 'refused', message: error.problem.message }]
      // One report cannot be read. It must not stop the others.
      const answers: Result[] = []
      for (const report of batch) answers.push(...(await this.deliver([report])))
      return answers
    }
  }

  // -------------------------------------------------------------- what the crew does

  /** Keeps a report on the phone and sends it when it can. Returns its number. */
  report(stop: CrewStop, kind: Kind, details: Details = {}): string {
    const report: Report = {
      key: crypto.randomUUID(), seq: Math.max(0, ...this.state.line.map((one) => one.seq)) + 1, member: this.state.day!.member.id, stop: stop.id, title: stop.title, kind,
      at: this.now().toISOString(), revision: stop.revision, ready: Date.now() + (STEPS.has(kind) ? TAKE_BACK : kind === 'check' || kind === 'count' ? REST : 0), tries: 0, outcome: 'waiting', message: '', ...details,
    }
    void this.setLine(add(this.state.line, report)).then(() => this.plan())
    return report.key
  }

  /** Takes a step back that has not been sent yet, or removes a report that the office could not use. */
  drop(key: string): void {
    void this.setLine(this.state.line.filter((report) => report.key !== key || (report.outcome === 'waiting' && report.tries > 0)))
  }

  block(isBlocked: boolean): void {
    sessionStorage.setItem('no-signal', isBlocked ? '1' : '0')
    this.failures = 0
    this.set({ isBlocked })
    if (isBlocked) this.set({ isReached: false })
    else void this.talk()
  }

  /** Everything leaves the phone at once, also without a signal. */
  async signOut(): Promise<void> {
    await this.store(forgetAll)
    localStorage.removeItem('crew-seen')
    await this.ask(() => post('/session/logout')).catch(() => localStorage.setItem(LATER, '1'))
    location.assign(this.state.demo ? '/' : '/crew')
  }
}

function photoForm(report: Report): FormData {
  const form = new FormData()
  form.set('key', report.key)
  form.set('stop_id', String(report.stop))
  form.set('purpose', report.purpose ?? 'problem')
  form.set('caption', report.text ?? '')
  form.set('file', report.picture ?? new Blob(), 'photo.jpg')
  return form
}

/** The signal can only be switched off when the first list has arrived. Before that there would be nothing to work with. */
export const canBlock = ({ day, isBlocked }: PhoneState) => day !== null || isBlocked

export const phone = new Phone()
export const usePhone = () => useSyncExternalStore(phone.subscribe, phone.snapshot)
