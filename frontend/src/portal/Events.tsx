import { Link } from 'react-router'

import type { PortalListed, Session } from '@/api/orders'
import { dollars, longDay } from '@/api/plans'
import { Loaded, useRead } from '@/components/data'
import { PlanDrawing } from '@/components/PlanDrawing'
import { State, orderTone } from '@/components/State'

export function Events({ session }: { session: Session }) {
  const events = useRead<PortalListed[]>('/portal/events')
  return (
    <div className="paper-page">
      <header className="page-head">
        <h1>Hello {session.name.split(' ')[0] || 'there'}.</h1>
        <p className="lead">Everything that you have planned with us.</p>
      </header>
      <Loaded from={events}>
        {(all) => (all.length ? (
          <ul className="event-list">
            {all.map((event) => (
              <li key={event.id}>
                <PlanDrawing pieces={event.plan.document.pieces} models={event.plan.document.models} />
                <div>
                  <h2><Link to={`/portal/events/${event.id}`}>{event.title}</Link></h2>
                  <p>{longDay(event.event_date)}, {event.guests} guests, {dollars(event.plan.total)}</p>
                  <p><State tone={orderTone(event.state, event.needs_person)}>{event.state_words}</State></p>
                  <p className={event.next.is_urgent ? 'is-urgent' : ''}>{event.next.text}</p>
                </div>
              </li>
            ))}
          </ul>
        ) : <p className="empty">Nothing yet. <a href="/plan">Draw your first event</a>, it takes a minute.</p>)}
      </Loaded>
    </div>
  )
}
