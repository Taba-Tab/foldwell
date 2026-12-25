/** The week of the three trucks. A stop is moved with the mouse, a finger or the keyboard, or with the buttons in its window. */

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type KeyboardEvent, type PointerEvent, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'

import { post } from '@/api/client'
import { type Board, type StopCard, type Trip, type Truck, addDays, hoursText, plainDay, shortDay } from '@/api/office'
import { minuteText, windowText } from '@/api/orders'
import { useMedia } from '@/components/hooks'
import { Loaded, useRead } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State } from '@/components/State'

import { PageHead } from './Shell'
import { CrewWindow, StopWindow } from './TruckWindows'
import { stopTone } from './stops'

/** Where a card lies: a truck or, without one, the line of open stops. Its day is agreed with the customer and never moves here. */
export interface Goal { truck: number | null; position: number }
interface Held { stop: StopCard; goal: Goal; by: 'pointer' | 'keys' }

const mondayOf = (day: string) => addDays(day, -((new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7))

export function Trucks() {
  const [asked, setAsked] = useSearchParams()
  const day = asked.get('day') ?? ''
  const path = `/office/trucks${day ? `?day=${mondayOf(day)}` : ''}`
  const found = useRead<Board>(path, { every: 30_000 })
  const show = (next: string) => setAsked(next ? { day: next } : {})
  return (
    <Loaded from={found}>
      {(board) => (
        <>
          <PageHead title={`Trucks, ${plainDay(board.first).replace(/, \d{4}$/, '')} to ${plainDay(board.days.at(-1)!)}`} lead="Driving times are estimates from a small table between the areas.">
            <button type="button" className="small-button" onClick={() => show(addDays(board.first, -7))}>Week before</button>
            <button type="button" className="small-button" onClick={() => show('')}>This week</button>
            <button type="button" className="small-button" onClick={() => show(addDays(board.first, 7))}>Next week</button>
          </PageHead>
          <Week key={board.first} board={board} path={path} chosen={Number(asked.get('stop')) || null} day={day} onChosen={(stop) => setAsked({ ...(day && { day }), ...(stop && { stop: String(stop) }) }, { replace: true })} />
        </>
      )}
    </Loaded>
  )
}

// -------------------------------------------------------------- moving

const allStops = (board: Board) => [...board.waiting, ...board.trips.flatMap((trip) => trip.stops)]
const tripOf = (board: Board, truck: number | null, day: string) => board.trips.find((trip) => trip.truck_id === truck && trip.day === day)
const lineOf = (board: Board, truck: number | null, day: string) => (truck === null ? board.waiting.filter((stop) => stop.day === day) : (tripOf(board, truck, day)?.stops ?? []))

function placeOf(board: Board, stop: StopCard): Goal {
  const truck = board.trips.find((trip) => trip.stops.some((one) => one.id === stop.id))?.truck_id ?? null
  return { truck, position: lineOf(board, truck, stop.day).findIndex((one) => one.id === stop.id) }
}

/** The board as it will look. The server answers a moment later with the real one, including times and warnings. */
function moved(board: Board, stop: StopCard, goal: Goal): Board {
  const without = (stops: StopCard[]) => stops.filter((one) => one.id !== stop.id)
  const put = (stops: StopCard[]) => { const line = without(stops); line.splice(goal.position, 0, stop); return line }
  const trips = board.trips.map((trip) => ({ ...trip, stops: trip.truck_id === goal.truck && trip.day === stop.day ? put(trip.stops) : without(trip.stops) }))
  if (goal.truck !== null && !tripOf(board, goal.truck, stop.day)) {
    trips.push({ id: -1, truck_id: goal.truck, day: stop.day, start: 420, leaves_at: 420, ends_at: 0, work: 0, volume: 0, weight: 0, stops: [stop], crew: [], warnings: [] })
  }
  return { ...board, trips, waiting: goal.truck === null ? put(board.waiting) : without(board.waiting) }
}

interface WeekProps { board: Board; path: string; chosen: number | null; day: string; onChosen: (stop: number | null) => void }

function Week({ board, path, chosen, day, onChosen }: WeekProps) {
  const queries = useQueryClient()
  const isNarrow = useMedia('(max-width: 1120px)')
  const [shownDay, setShownDay] = useState(board.days.includes(day) ? day : board.days.includes(board.today) ? board.today : board.first)
  const [held, setHeld] = useState<Held | null>(null)
  const [crew, setCrew] = useState<{ truck: Truck; day: string } | null>(null)
  const [said, setSaid] = useState('')
  const box = useRef<HTMLDivElement>(null)
  const days = isNarrow ? [shownDay] : board.days

  const sending = useMutation({
    mutationFn: ({ stop, goal }: { stop: StopCard; goal: Goal }) => post<Board>(`/office/trucks/stops/${stop.id}`, { truck_id: goal.truck, position: goal.position }),
    onMutate: async ({ stop, goal }) => {
      await queries.cancelQueries({ queryKey: [path] })
      const before = queries.getQueryData<Board>([path])
      if (before) queries.setQueryData([path], moved(before, stop, goal))
      return before
    },
    onError: (_error, _wish, before) => queries.setQueryData([path], before),
    onSuccess: async (answer, { stop }) => {
      queries.setQueryData([path], answer)
      const trip = answer.trips.find((one) => one.stops.some((other) => other.id === stop.id))
      setSaid(trip ? `${stop.title} is on ${answer.trucks.find((truck) => truck.id === trip.truck_id)?.name}. ${trip.warnings.map((warning) => warning.text).join(' ')}` : `${stop.title} has no truck.`)
      await queries.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] !== path })
    },
  })
  const move = useCallback((stop: StopCard, goal: Goal) => {
    const now = placeOf(board, stop)
    if (now.truck !== goal.truck || (goal.truck !== null && now.position !== goal.position)) sending.mutate({ stop, goal })
  }, [board, sending])

  // After a move with the keyboard, the card stands somewhere else in the page. The focus follows it.
  const follow = useRef<number | null>(null)
  useEffect(() => {
    if (follow.current === null) return
    const isElsewhere = document.activeElement !== document.body && !document.activeElement?.closest('[data-stop]')
    if (isElsewhere && !held) follow.current = null
    else box.current?.querySelector<HTMLElement>(`[data-stop="${follow.current}"]`)?.focus()
  }, [board, held])
  const letGo = () => { follow.current = null; setHeld(null) }

  const shown = useMemo(() => (held ? moved(board, held.stop, held.goal) : board), [board, held])
  const drag = useDrag({ board, box, onHeld: setHeld, onDrop: move })
  const nameOf = (truck: number | null) => (truck === null ? 'no truck' : (board.trucks.find((one) => one.id === truck)?.name ?? ''))

  function keys(event: KeyboardEvent, stop: StopCard): void {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      follow.current = stop.id
      if (held) {
        move(held.stop, held.goal)
        setHeld(null)
      } else if (event.key === 'Enter' || !stop.can_move) {
        onChosen(stop.id)
      } else {
        setHeld({ stop, goal: placeOf(board, stop), by: 'keys' })
        setSaid(`${stop.title} picked up. Arrow keys move it, Enter puts it down, Escape cancels.`)
      }
      return
    }
    if (event.key === 'Tab') return letGo()
    if (!held) return
    if (event.key === 'Escape') {
      event.preventDefault()
      setHeld(null)
      setSaid('Back where it was.')
      return
    }
    const step = { ArrowUp: -1, ArrowDown: 1 }[event.key]
    if (!step) return
    event.preventDefault()
    follow.current = stop.id
    const goal = next(board, held, step)
    setHeld({ ...held, goal })
    setSaid(`${nameOf(goal.truck)}, place ${goal.position + 1}`)
  }

  const cell = (truck: Truck | null, date: string): ReactNode => {
    const line = lineOf(shown, truck?.id ?? null, date)
    const trip = truck ? tripOf(shown, truck.id, date) : undefined
    const canDrop = held !== null && held.stop.day === date
    return (
      <div key={date} className={`truck-cell${date === board.today ? ' is-today' : ''}${canDrop ? ' can-drop' : held ? ' is-away' : ''}`} data-truck={truck?.id ?? 0} data-day={date} role="group" aria-label={`${truck?.name ?? 'No truck yet'}, ${shortDay(date)}`}>
        {truck && trip && (line.length > 0 || trip.crew.length > 0) && <TripHead truck={truck} trip={trip} onCrew={() => setCrew({ truck, day: date })} />}
        {truck && !(trip && (line.length > 0 || trip.crew.length > 0)) && <button type="button" className="empty-trip" onClick={() => setCrew({ truck, day: date })}>Free</button>}
        <ol>
          {line.map((stop) => (
            <Card
              key={stop.id} stop={stop} isHeld={held?.stop.id === stop.id} warning={trip?.warnings.find((warning) => warning.stop_id === stop.id)?.text}
              onKeys={(event) => keys(event, stop)} onDown={(event) => drag(event, stop)} onOpen={() => onChosen(stop.id)}
            />
          ))}
        </ol>
        {trip?.warnings.filter((warning) => warning.stop_id === null).map((warning) => <p key={warning.text} className="warning">{warning.text}</p>)}
      </div>
    )
  }

  const open = allStops(board).find((stop) => stop.id === chosen)
  return (
    <>
      {sending.error && <ProblemNote problem={problemOf(sending.error)} />}
      {isNarrow && (
        <div className="day-tabs" role="group" aria-label="Day">
          {board.days.map((date) => <button key={date} type="button" aria-pressed={date === shownDay} onClick={() => setShownDay(date)}>{shortDay(date)}{board.waiting.some((stop) => stop.day === date) && <span className="dot" title="Stops without a truck" />}</button>)}
        </div>
      )}
      <div className={`truck-board${held ? ' is-moving' : ''}`} ref={box} onPointerDownCapture={letGo} style={{ '--days': days.length } as React.CSSProperties}>
        {!isNarrow && <><span /> {days.map((date) => <p key={date} className={`board-day${date === board.today ? ' is-today' : ''}`}>{shortDay(date)}{date === board.today && <small>today</small>}</p>)}</>}
        <p className="board-name"><b>No truck yet</b></p>
        {days.map((date) => cell(null, date))}
        {board.trucks.map((truck) => [
          <p key={truck.id} className="board-name"><b>{truck.name}</b><span className="numbers">{truck.volume.toLocaleString('en-US')} cu ft<br />{truck.weight.toLocaleString('en-US')} lb</span></p>,
          ...days.map((date) => cell(truck, date)),
        ])}
      </div>
      <p className="fine board-help">Drag a stop to another truck, or open it with a click. With the keyboard: Space picks it up, the arrow keys move it, Enter puts it down.</p>
      <p className="hidden" role="status">{said}</p>
      {open && <StopWindow key={open.id} stop={open} board={board} isBusy={sending.isPending} onMove={(goal) => { move(open, goal); onChosen(null) }} onClose={() => onChosen(null)} />}
      {crew && <CrewWindow truck={crew.truck} day={crew.day} board={board} path={path} onClose={() => setCrew(null)} />}
    </>
  )
}

/** One step up or down: first inside of the line, then to the end or the start of the next truck. */
function next(board: Board, { stop, goal }: Held, step: number): Goal {
  const rows: (number | null)[] = [null, ...board.trucks.map((truck) => truck.id)]
  const lengthOf = (truck: number | null) => lineOf(board, truck, stop.day).filter((one) => one.id !== stop.id).length
  const last = goal.truck === null ? 0 : lengthOf(goal.truck)
  const inside = goal.position + step
  if (goal.truck !== null && inside >= 0 && inside <= last) return { ...goal, position: inside }
  const row = rows[rows.indexOf(goal.truck) + step]
  if (row === undefined) return goal
  return { truck: row, position: step > 0 || row === null ? 0 : lengthOf(row) }
}

// -------------------------------------------------------------- one trip and its cards

function TripHead({ truck, trip, onCrew }: { truck: Truck; trip: Trip; onCrew: () => void }) {
  const full = Math.max(trip.volume / truck.volume, trip.weight / truck.weight)
  return (
    <button type="button" className="trip-head" onClick={onCrew}>
      <b>{trip.crew.map((person) => person.name.split(' ')[0]).join(', ') || 'Who drives?'}</b>
      {trip.stops.length > 0 && trip.id > 0 && (
        <>
          <span className="numbers">leaves {minuteText(trip.leaves_at)}, {hoursText(trip.work)}</span>
          <span className="load-bar" aria-hidden="true"><i className={full > 1 ? 'is-over' : ''} style={{ width: `${Math.min(100, full * 100)}%` }} /></span>
          <span className="numbers">{Math.round(full * 100)}% full</span>
        </>
      )}
    </button>
  )
}

/** The card already shows the name of the event, so its warning starts with what is wrong. */
function inside(warning: string, title: string): string {
  const text = warning.startsWith(`${title}: `) ? warning.slice(title.length + 2) : warning
  return text.charAt(0).toUpperCase() + text.slice(1)
}

interface CardProps { stop: StopCard; isHeld: boolean; warning?: string; onKeys: (event: KeyboardEvent) => void; onDown: (event: PointerEvent) => void; onOpen: () => void }

function Card({ stop, isHeld, warning, onKeys, onDown, onOpen }: CardProps) {
  return (
    <li>
      <div className={`stop-card is-${stop.kind}${isHeld ? ' is-held' : ''}${stop.can_move ? '' : ' is-fixed'}`} data-stop={stop.id} tabIndex={0} role="button" onKeyDown={onKeys} onPointerDown={onDown} onClick={onOpen}>
        <span className="stop-kind">{stop.kind === 'delivery' ? 'Bring' : 'Pick up'}</span>
        <b>{stop.title}</b>
        <span className="numbers">{stop.arrive === null ? windowText(stop.window) : `about ${minuteText(stop.arrive)}`}</span>
        <span>{stop.place}</span>
        {stop.state !== 'planned' && <State tone={stopTone(stop)}>{stop.state_words}</State>}
        {warning && <span className="warning">{inside(warning, stop.title)}</span>}
      </div>
    </li>
  )
}

// -------------------------------------------------------------- dragging with mouse and finger

interface DragProps { board: Board; box: React.RefObject<HTMLDivElement | null>; onHeld: (held: Held | null) => void; onDrop: (stop: StopCard, goal: Goal) => void }

/** The mouse drags at once. A finger holds for a moment first, so that the page can still be scrolled. */
function useDrag({ board, box, onHeld, onDrop }: DragProps) {
  return useCallback((event: PointerEvent, stop: StopCard) => {
    if (event.button !== 0 || !stop.can_move) return
    const card = event.currentTarget as HTMLElement
    const [startX, startY, isTouch] = [event.clientX, event.clientY, event.pointerType === 'touch']
    const place = card.getBoundingClientRect()
    let ghost: HTMLElement | null = null
    let goal = placeOf(board, stop)
    let [x, y] = [startX, startY]

    const lift = () => {
      ghost = card.cloneNode(true) as HTMLElement
      ghost.className += ' is-flying'
      ghost.removeAttribute('data-stop')
      Object.assign(ghost.style, { left: `${place.left}px`, top: `${place.top}px`, width: `${place.width}px` })
      document.body.append(ghost)
      onHeld({ stop, goal, by: 'pointer' })
    }
    const waiting = isTouch ? setTimeout(lift, 280) : 0
    const over = (): Goal | null => {
      const cell = document.elementsFromPoint(x, y).find((element) => element.matches('.truck-cell')) as HTMLElement | undefined
      if (!cell || !box.current?.contains(cell) || cell.dataset.day !== stop.day) return null
      const others = [...cell.querySelectorAll<HTMLElement>('.stop-card')].filter((other) => other.dataset.stop !== String(stop.id))
      const position = others.filter((other) => { const area = other.getBoundingClientRect(); return y > area.top + area.height / 2 }).length
      return { truck: Number(cell.dataset.truck) || null, position }
    }
    const move = (now: globalThis.PointerEvent) => {
      ;[x, y] = [now.clientX, now.clientY]
      const [dx, dy] = [x - startX, y - startY]
      if (!ghost) {
        if (Math.hypot(dx, dy) < 6) return
        if (isTouch) return end()
        lift()
      }
      now.preventDefault()
      ghost!.style.translate = `${dx}px ${dy}px`
      show()
    }
    const show = () => {
      const found = over()
      if (!found || (found.truck === goal.truck && found.position === goal.position)) return
      goal = found
      onHeld({ stop, goal, by: 'pointer' })
    }
    // Near the upper or lower edge the page moves along, so that every truck can be reached.
    const rolling = setInterval(() => {
      const step = y > innerHeight - 50 ? 12 : y < 50 ? -12 : 0
      if (!ghost || !step) return
      scrollBy(0, step)
      show()
    }, 16)
    const end = () => {
      clearTimeout(waiting)
      clearInterval(rolling)
      removeEventListener('pointermove', move)
      removeEventListener('pointerup', drop)
      removeEventListener('pointercancel', end)
      removeEventListener('touchmove', still)
      removeEventListener('keydown', escape)
      if (!ghost) return
      ghost.remove()
      onHeld(null)
      // The click that follows a drag must not open the window.
      addEventListener('click', stopClick, { capture: true, once: true })
      setTimeout(() => removeEventListener('click', stopClick, { capture: true }), 50)
    }
    const drop = (last: globalThis.PointerEvent) => {
      ;[x, y] = [last.clientX, last.clientY]
      const found = ghost && over()
      end()
      if (found) onDrop(stop, found)
    }
    const still = (touch: TouchEvent) => { if (ghost) touch.preventDefault() }
    const escape = (key: globalThis.KeyboardEvent) => { if (key.key === 'Escape') end() }
    addEventListener('pointermove', move)
    addEventListener('pointerup', drop)
    addEventListener('pointercancel', end)
    addEventListener('touchmove', still, { passive: false })
    addEventListener('keydown', escape)
  }, [board, box, onDrop, onHeld])
}

const stopClick = (event: Event) => { event.stopPropagation(); event.preventDefault() }
