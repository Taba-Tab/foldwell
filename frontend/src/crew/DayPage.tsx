/** The stops of yesterday, today and tomorrow, in the order of the road */

import { useState } from 'react'
import { Link } from 'react-router'

import { minuteText, windowText } from '@/api/orders'
import { dayText } from '@/api/plans'
import { type Tone, State } from '@/components/State'

import { Screen } from './App'
import { type CrewStop, stateOf } from './line'
import { phone, usePhone } from './phone'
import { stateWords } from './words'

export const stopTone = (state: string): Tone => (state === 'done' ? 'ok' : state === 'cancelled' ? 'act' : state === 'planned' ? 'off' : 'wait')

export function DayPage() {
  const { day, line } = usePhone()
  const today = phone.today()
  const [asked, setAsked] = useState('')
  // A phone that stays open over night must not keep showing the day before.
  const chosen = [asked, today].find((date) => day!.days.includes(date)) ?? day!.today
  const trips = day!.trips.filter((trip) => trip.day === chosen)
  const count = (date: string) => day!.trips.filter((trip) => trip.day === date).reduce((sum, trip) => sum + trip.stops.filter((stop) => !['done', 'cancelled'].includes(stateOf(stop, line))).length, 0)
  const names = (date: string) => (date === today ? 'Today' : date < today ? 'Yesterday' : 'Tomorrow')
  return (
    <Screen title={dayText(chosen)} lead={day!.member.name} bar={<Link className="crew-button is-wrong" to="/crew/wrong">Something is wrong</Link>}>
      <div className="crew-days" role="group" aria-label="Day">
        {day!.days.map((date) => <button key={date} type="button" aria-pressed={date === chosen} onClick={() => setAsked(date)}>{names(date)}{count(date) > 0 && <b>{count(date)}</b>}</button>)}
      </div>
      {trips.length === 0 && <p className="crew-empty">{chosen === today ? 'No stops for you today.' : `No stops ${names(chosen).toLowerCase()}.`}</p>}
      {trips.map((trip) => (
        <section key={trip.id} className="crew-trip">
          <h2>{trip.truck}</h2>
          <p>Leaves at {minuteText(trip.start)}{others(trip.crew, day!.member.name)}</p>
          <ol>{trip.stops.map((stop, i) => <StopCard key={stop.id} stop={stop} place={i + 1} state={stateOf(stop, line)} />)}</ol>
        </section>
      ))}
    </Screen>
  )
}

function others(crew: string[], me: string): string {
  const names = crew.filter((name) => name !== me).map((name) => name.split(' ')[0])
  return names.length ? `, with ${names.join(' and ')}` : ''
}

function StopCard({ stop, place, state }: { stop: CrewStop; place: number; state: string }) {
  return (
    <li>
      <Link to={`/crew/stops/${stop.id}`} className={`crew-stop is-${stop.kind}${state === 'done' || state === 'cancelled' ? ' is-over' : ''}`}>
        <span className="crew-place">{place}</span>
        <span className="crew-kind">{stop.kind === 'delivery' ? 'Bring' : 'Pick up'}{stop.arrive !== null && <span className="numbers">about {minuteText(stop.arrive)}</span>}</span>
        <b>{stop.title}</b>
        <span>{stop.address || stop.place}</span>
        <span className="numbers">{windowText(stop.window)}{stop.is_exact && ', exact time'}</span>
        <State tone={stopTone(state)}>{stateWords(stop, state)}</State>
      </Link>
    </li>
  )
}

/** "Something is wrong" is one tap away everywhere. From the list, the phone first asks at which stop. */
export function WhichStop() {
  const { day } = usePhone()
  const stops = day!.trips.filter((trip) => trip.day === phone.today()).flatMap((trip) => trip.stops)
  return (
    <Screen title="At which stop?" back="/crew">
      {stops.length === 0 && <p className="crew-empty">You have no stops today. Please call the office.</p>}
      <ul className="crew-choices">{stops.map((stop) => <li key={stop.id}><Link className="crew-button" to={`/crew/stops/${stop.id}/wrong`}>{stop.title}<small>{stop.place}</small></Link></li>)}</ul>
    </Screen>
  )
}
