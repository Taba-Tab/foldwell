/** Two windows of the truck board: one stop with a proposal for each truck, and the people of one trip. */

import { useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Link } from 'react-router'

import { post } from '@/api/client'
import type { Board, Fit, StopCard, Truck } from '@/api/office'
import { minuteText, windowText } from '@/api/orders'
import { longDay } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State } from '@/components/State'

import type { Goal } from './Trucks'
import { stopTone } from './stops'

interface StopProps { stop: StopCard; board: Board; isBusy: boolean; onMove: (goal: Goal) => void; onClose: () => void }

export function StopWindow({ stop, board, isBusy, onMove, onClose }: StopProps) {
  const fits = useRead<Fit[]>(`/office/trucks/stops/${stop.id}/fits`, { on: stop.can_move })
  const now = board.trips.find((trip) => trip.stops.some((one) => one.id === stop.id))
  return (
    <Dialog title={stop.title} onClose={onClose}>
      <dl className="plain-facts">
        <div><dt>{stop.kind === 'delivery' ? 'Bring it' : 'Pick it up'}</dt><dd>{longDay(stop.day)}, {windowText(stop.window)}{stop.is_exact && ', at an exact time'}</dd></div>
        <div><dt>Place</dt><dd>{stop.place}, {stop.guests} guests</dd></div>
        <div><dt>Customer</dt><dd>{stop.customer || 'No name yet'}</dd></div>
        <div><dt>Load</dt><dd>{stop.pieces} pieces, {stop.volume.toLocaleString('en-US')} cu ft, {stop.weight.toLocaleString('en-US')} lb</dd></div>
        <div><dt>State</dt><dd><State tone={stopTone(stop)}>{stop.state_words}</State></dd></div>
      </dl>
      {stop.can_move ? (
        <Loaded from={fits}>
          {(trucks) => (
            <ul className="fits" aria-label="Trucks">
              {trucks.map((truck) => {
                const isHere = now?.truck_id === truck.truck_id
                return (
                  <li key={truck.truck_id}>
                    <div>
                      <h3>{truck.name}</h3>
                      <p>{truck.stops === 0 ? 'Nothing else on this day' : `${truck.stops} other ${truck.stops === 1 ? 'stop' : 'stops'} on this day`}</p>
                      {truck.warnings.map((text) => <p key={text} className="warning">{text}</p>)}
                      {truck.warnings.length === 0 && <p><State tone="ok">Fits</State></p>}
                    </div>
                    <button type="button" className={`small-button${truck.warnings.length || isHere ? '' : ' is-main'}`} disabled={isHere || isBusy} onClick={() => onMove({ truck: truck.truck_id, position: truck.position })}>{isHere ? 'It is here' : 'Put it here'}</button>
                  </li>
                )
              })}
            </ul>
          )}
        </Loaded>
      ) : <p>The crew is already on its way with this stop, so it stays where it is. Call them if something has to change.</p>}
      <p className="dialog-buttons">
        <Link className="small-button" to={`/office/orders/${stop.order_id}#road`}>Open order F-{stop.number}</Link>
        {now && stop.can_move && <button type="button" className="text-button" disabled={isBusy} onClick={() => onMove({ truck: null, position: 0 })}>Take it off the truck</button>}
      </p>
    </Dialog>
  )
}

const STARTS = Array.from({ length: 41 }, (_, i) => 180 + i * 30)

export function CrewWindow({ truck, day, board, path, onClose }: { truck: Truck; day: string; board: Board; path: string; onClose: () => void }) {
  const queries = useQueryClient()
  const trip = board.trips.find((one) => one.truck_id === truck.id && one.day === day)
  const [crew, setCrew] = useState(() => new Set(trip?.crew.map((person) => person.id)))
  const [start, setStart] = useState(trip?.start ?? 420)
  const saving = useSend((body: unknown) => post<Board>('/office/trucks/trips', body), (answer) => {
    queries.setQueryData([path], answer)
    onClose()
  })
  const elsewhere = new Map(board.trips.filter((one) => one.day === day && one.truck_id !== truck.id).flatMap((one) => one.crew.map((person) => [person.id, board.trucks.find((other) => other.id === one.truck_id)?.name ?? ''])))
  const toggle = (id: number) => setCrew((old) => { const next = new Set(old); if (!next.delete(id)) next.add(id); return next })
  const save = (event: FormEvent) => {
    event.preventDefault()
    saving.mutate({ truck_id: truck.id, day, crew: [...crew], start })
  }
  return (
    <Dialog title={`${truck.name}, ${longDay(day)}`} onClose={onClose}>
      <form className="form" onSubmit={save}>
        {saving.error && <ProblemNote problem={problemOf(saving.error)} />}
        <fieldset className="checks">
          <legend>Who is on it?</legend>
          {board.people.map((person) => (
            <label key={person.id} className="check"><input type="checkbox" checked={crew.has(person.id)} onChange={() => toggle(person.id)} /><span>{person.name}{elsewhere.has(person.id) && <small>Also on {elsewhere.get(person.id)} that day</small>}</span></label>
          ))}
        </fieldset>
        <label className="field"><span>Leaves the warehouse at</span><select value={start} onChange={(event) => setStart(Number(event.target.value))}>{STARTS.map((minute) => <option key={minute} value={minute}>{minuteText(minute)}</option>)}</select></label>
        <div className="dialog-buttons">
          <button className="button button-blue" disabled={saving.isPending}>{saving.isPending ? 'Saving' : 'Save'}</button>
          {trip && trip.id > 0 && trip.stops.length > 0 && <a className="small-button" href={`/api/office/trucks/trips/${trip.id}/load-list.pdf`} target="_blank" rel="noreferrer">Load list as PDF</a>}
        </div>
      </form>
    </Dialog>
  )
}
