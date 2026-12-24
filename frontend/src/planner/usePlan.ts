/** The drawing on the table: its history, what the server says about it, and what is still on its way. */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { type Problem, post } from '@/api/client'
import type { PlanView, Version } from '@/api/plans'
import { problemOf } from '@/components/Notice'
import { type Answers, type Piece, type PlanDocument, complete, slim } from '@/plan/types'

export type Look<V extends PlanView = PlanView> = (document: PlanDocument, signal: AbortSignal, versions: boolean) => Promise<V>
export type Point = { x: number; y: number } | null

interface Table { past: PlanDocument[]; now: PlanDocument; next: PlanDocument[]; key: string; near: Point }

export const lookAtPlan: Look = (document, signal, versions) => post<PlanView>(`/plans/price${versions ? '?versions=true' : ''}`, document, signal)

const idOf = (document: PlanDocument) => JSON.stringify(document)
/** These answers only change the price. All others change the drawing. */
const ONLY_PRICE = new Set<keyof Answers>(['event_date', 'zip', 'ground', 'delivery_day', 'pickup_day', 'options'])
export const changesDrawing = (answers: Partial<Answers>) => Object.keys(answers).some((name) => !ONLY_PRICE.has(name as keyof Answers))

interface Asking {
  /** A new drawing also goes through `look`, because its price is not the one of the website. */
  always?: boolean
  /** The three versions of the event */
  hasVersions?: boolean
}

/** `look` asks the server about a drawing. Portal and office pass their own question, because an order has its own prices. */
export function usePlan<V extends PlanView>(first: V, look: Look<V>, { always = false, hasVersions = true }: Asking = {}) {
  const [table, setTable] = useState<Table>({ past: [], now: first.document, next: [], key: '', near: null })
  const [view, setView] = useState<V>(first)
  const [versions, setVersions] = useState<Version[]>(first.versions)
  const [wished, setWished] = useState<Answers | null>(null)
  const [isWaiting, setWaiting] = useState(false)
  const [problem, setProblem] = useState<Problem | null>(null)
  const known = useRef(new Map([[idOf(first.document), first]]))
  const running = useRef<AbortController | null>(null)

  /** Only the newest question counts. An answer that comes later than a newer question is thrown away. */
  const ask = useCallback(async (work: (signal: AbortSignal) => Promise<void>) => {
    running.current?.abort()
    const mine = new AbortController()
    running.current = mine
    setWaiting(true)
    setProblem(null)
    try {
      await work(mine.signal)
    } catch (error) {
      if (!mine.signal.aborted) setProblem(problemOf(error))
    } finally {
      if (running.current === mine) {
        setWaiting(false)
        setWished(null)
      }
    }
  }, [])
  useEffect(() => () => running.current?.abort(), [])

  const receive = useCallback((answer: V) => {
    known.current.set(idOf(answer.document), answer)
    setView(answer)
    if (answer.versions.length) setVersions(answer.versions)
  }, [])

  const read = useCallback((document: PlanDocument, withVersions = false) => {
    const old = known.current.get(idOf(document))
    if (old && !withVersions) {
      running.current?.abort()
      setWaiting(false)
      setProblem(null)
      setView(old)
      return
    }
    void ask(async (signal) => {
      const answer = await look(document, signal, withVersions)
      known.current.set(idOf(document), answer)
      receive(answer)
    })
  }, [ask, look, receive])

  /** Puts a new drawing on the table. Steps with the same key become one step for "undo". */
  const put = useCallback((now: PlanDocument, near: Point, key = '') => {
    setTable((old) => (key && old.key === key ? { ...old, now, near } : { past: [...old.past.slice(-60), old.now], now, next: [], key, near }))
  }, [])

  const pieces = useMemo(() => table.now.pieces.map(complete), [table.now])

  /** Something was changed by hand. The browser draws it at once, and the server says what it means. */
  const change = useCallback((changed: Piece[], near: Point = null, key = '') => {
    const now = { ...table.now, pieces: changed.map(slim), touched: true }
    put(now, near, key)
    read(now)
  }, [table.now, put, read])

  /** Other answers. The server draws again, or keeps the layout and adds what is missing. */
  const answer = useCallback((changes: Partial<Answers>, keep = false) => {
    const answers = { ...(wished ?? table.now.answers), ...changes }
    setWished(answers)
    void ask(async (signal) => {
      let found: V
      if (changesDrawing(changes)) {
        const drawn = await post<PlanView>('/plans/guests', { document: table.now, answers, keep }, signal)
        found = always ? await look(drawn.document, signal, hasVersions) : (drawn as V)
      } else {
        found = await look({ ...table.now, answers }, signal, hasVersions)
      }
      put(found.document, null)
      receive(found)
    })
  }, [always, ask, hasVersions, look, put, receive, table.now, wished])

  /** A finished drawing, for example one of the ways out. */
  const take = useCallback((document: PlanDocument) => {
    put(document, null)
    read(document, hasVersions)
  }, [hasVersions, put, read])

  const go = useCallback((back: boolean) => {
    const goal = back ? table.past.at(-1) : table.next[0]
    if (!goal) return
    setTable((old) => (back
      ? { past: old.past.slice(0, -1), now: goal, next: [old.now, ...old.next], key: '', near: null }
      : { past: [...old.past, old.now], now: goal, next: old.next.slice(1), key: '', near: null }))
    read(goal)
  }, [read, table])

  return {
    document: table.now, pieces, near: table.near, view, versions, problem, isWaiting, isChanged: table.past.length > 0,
    answers: wished ?? table.now.answers, change, answer, take, setProblem,
    /** Asks again, for example after another discount. */
    again: useCallback(() => {
      known.current.clear()
      read(table.now, hasVersions)
    }, [hasVersions, read, table.now]),
    undo: table.past.length ? () => go(true) : null,
    redo: table.next.length ? () => go(false) : null,
  }
}

export type Plan = ReturnType<typeof usePlan<PlanView>>
