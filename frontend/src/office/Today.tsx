/** One question: what needs a person now? Beside it, the trucks of the day. */

import { Link } from 'react-router'

import { type Task, type Today as Facts, type Trip, hoursText } from '@/api/office'
import { minuteText } from '@/api/orders'
import { longDay } from '@/api/plans'
import { Loaded, useRead } from '@/components/data'
import { State } from '@/components/State'

import { PageHead } from './Shell'
import { stopTone } from './stops'

const KINDS: Record<string, string> = {
  payment: 'Payments', stock: 'Stock', crew: 'Crew', truck: 'Trucks', contract: 'Contracts', money: 'Balances', inquiry: 'Inquiries',
  change: 'Changes', damage: 'Damage', message: 'Messages', returns: 'Returns',
}

export function Today() {
  const found = useRead<Facts>('/office/today', { every: 30_000 })
  return <Loaded from={found}>{(facts) => <Page facts={facts} />}</Loaded>
}

function Page({ facts }: { facts: Facts }) {
  const { now, soon, board } = facts
  const free = board.trucks.filter((truck) => !board.trips.some((trip) => trip.truck_id === truck.id && trip.stops.length))
  return (
    <>
      <PageHead title={longDay(facts.today).replace(/, \d{4}$/, '')} lead={now.length ? `${now.length} ${now.length === 1 ? 'thing needs' : 'things need'} a person.` : 'Nothing needs a person right now.'} />
      <div className="today">
        <div>
          {now.length > 0 ? <><h2 className="hidden">What needs a person now</h2><Tasks tasks={now} isNow /></> : (
            <p className="all-done"><State tone="ok">All payments are matched, every stop has a truck, and every message has an answer.</State></p>
          )}
          {soon.length > 0 && <><h2>Also waiting</h2><Tasks tasks={soon} /></>}
        </div>
        <aside aria-label="Trucks of today">
          <h2>On the road today</h2>
          {board.trips.filter((trip) => trip.stops.length).map((trip) => <Road key={trip.id} trip={trip} name={board.trucks.find((truck) => truck.id === trip.truck_id)?.name ?? ''} />)}
          {free.length > 0 && <p className="fine">{free.map((truck) => truck.name).join(' and ')} {free.length === 1 ? 'stays' : 'stay'} in the yard today.</p>}
          <p><Link to="/office/trucks">All trucks of the week</Link></p>
        </aside>
      </div>
    </>
  )
}

/** The kind stands once at the left, like the margin of a list on paper. */
/** Order numbers stay in one line: a browser may break after the hyphen of F-1069. */
const unbroken = (text: string) => text.split(/(\bF-\d+)/).map((part, i) => (i % 2 ? <span key={i} className="nowrap">{part}</span> : part))

function Tasks({ tasks, isNow = false }: { tasks: Task[]; isNow?: boolean }) {
  const kinds = [...new Set(tasks.map((task) => task.kind))]
  return (
    <div className="tasks">
      {kinds.map((kind) => {
        const mine = tasks.filter((task) => task.kind === kind)
        return (
          <section key={kind} className={isNow ? 'is-now' : ''}>
            <h3>{KINDS[kind] ?? kind}{mine.length > 1 && <span className="numbers"> {mine.length}</span>}</h3>
            <ul>
              {mine.map((task) => (
                <li key={task.link + task.title}>
                  <div><p className="task-title">{task.title}</p><p>{unbroken(task.text)}</p></div>
                  <Link className="small-button" to={task.link}>{task.button}</Link>
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </div>
  )
}

function Road({ trip, name }: { trip: Trip; name: string }) {
  return (
    <section className="road-of-truck">
      <header><h3>{name}</h3><p>{trip.crew.map((person) => person.name.split(' ')[0]).join(' and ') || 'Nobody yet'}<br /><span className="numbers">{minuteText(trip.leaves_at)} to {minuteText(trip.ends_at)}, {hoursText(trip.work)}</span></p></header>
      <ol>
        {trip.stops.map((stop) => (
          <li key={stop.id} className={stop.state === 'done' ? 'is-done' : ''}>
            <span className="numbers">{minuteText(stop.arrive ?? stop.window[0])}</span>
            <div>
              <Link to={`/office/orders/${stop.order_id}`}>{stop.title}</Link>
              <p>{stop.kind === 'delivery' ? 'Delivery' : 'Pickup'}, {stop.place}</p>
              <State tone={stopTone(stop)}>{stop.state_words}</State>
            </div>
          </li>
        ))}
      </ol>
      {trip.warnings.map((warning) => <p key={warning.text} className="warning">{warning.text}</p>)}
    </section>
  )
}
