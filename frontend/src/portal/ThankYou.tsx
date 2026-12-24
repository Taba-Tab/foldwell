/** The page after the payment. It never decides that something is paid. It asks the server until the message has arrived. */

import { useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router'

import { post } from '@/api/client'
import type { Booking as Facts, PaymentState } from '@/api/orders'
import { dollars, longDay } from '@/api/plans'
import { useRead } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'

import { BesidePlan } from './Booking'

export function ThankYou() {
  const { code = '' } = useParams()
  const payment = Number(useSearchParams()[0].get('payment'))
  const check = useQuery({
    queryKey: ['check', code, payment],
    queryFn: () => post<PaymentState>(`/bookings/${code}/check`, { payment }),
    refetchInterval: (query) => (query.state.data?.is_final ? false : 1500),
    enabled: payment > 0,
    staleTime: Infinity,
  })
  const state = check.data
  const booking = useRead<Facts>(`/bookings/${code}?after=${state?.is_final ?? false}`)
  return (
    <div className="paper-page">
      <div className="booking" aria-live="polite">
        <header className="page-head">{state?.is_final ? <Result state={state} booking={booking.data} code={code} /> : (
          <>
            <h1>We are checking your payment.</h1>
            <p className="lead">The payment service tells us as soon as it has your money. That takes a few seconds, sometimes a little longer. You can close this page: the booking arrives without it.</p>
            <p className="checking" aria-hidden="true"><span /><span /><span /></p>
            {check.error && <ProblemNote problem={problemOf(check.error)} />}
          </>
        )}</header>
        {booking.data && <BesidePlan booking={booking.data} />}
      </div>
    </div>
  )
}

function Result({ state, booking, code }: { state: PaymentState; booking?: Facts; code: string }) {
  if (state.state === 'paid' && state.needs_person) {
    return (
      <>
        <h1>Your payment came a little too late.</h1>
        <p className="lead">We have your {dollars(state.amount)}, and nothing is lost. But the time to hold your plan was over, and something on it is taken now.</p>
        <p><Link className="button" to={`/booking/${code}`}>See what we can do</Link></p>
      </>
    )
  }
  if (state.state === 'paid') {
    return (
      <>
        <h1>{state.is_rest ? 'Everything is paid.' : booking ? `${longDay(booking.event_date).split(',').slice(0, 2).join(',')} is yours.` : 'The date is yours.'}</h1>
        <p className="lead">{dollars(state.amount)} arrived. {state.is_rest ? 'The receipt is on the page of your event.' : 'Everything on the plan is reserved, and the confirmation is on its way to you.'}</p>
        {booking && <p className="dialog-buttons">{booking.is_mine ? <Link className="button" to={`/portal/events/${booking.id}`}>Open my event</Link> : <Link className="button" to="/portal">Sign in to my event</Link>}</p>}
      </>
    )
  }
  return (
    <>
      <h1>{state.state === 'declined' ? 'The card was declined.' : 'The payment page has closed.'}</h1>
      <p className="lead">Nothing was paid, and nothing is booked yet. You can try again.</p>
      <p><Link className="button" to={`/booking/${code}`}>Back to the booking</Link></p>
    </>
  )
}
