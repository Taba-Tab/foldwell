/** A quote of the office: the plan with its price. It holds nothing, and it says so. */

import { useParams } from 'react-router'

import { post } from '@/api/client'
import type { Booking as Facts } from '@/api/orders'
import { longDay } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'
import { PriceTable } from '@/components/PriceTable'

import { BesidePlan } from './Booking'

export function Quote() {
  const { code = '' } = useParams()
  const found = useRead<Facts>(`/bookings/${code}`)
  const book = useSend(() => post<{ code: string }>('/bookings', { quote: code }), (booking) => location.assign(`/booking/${booking.code}`))
  return (
    <div className="paper-page">
      <Loaded from={found}>
        {(quote) => (
          <div className="booking">
            <header className="page-head">
              <h1>{quote.title}, planned for you</h1>
              <p className="lead">
                {quote.state !== 'quote' ? `This quote is ${quote.state_words.toLowerCase()} by now.`
                  : quote.quote_over ? 'This quote has ended. Write to us, and we will make a new one with the prices of today.'
                    : <>{quote.plan.words} The price is good until {longDay(quote.quote_ends_on!)}. Nothing is held yet, so the pieces can still go to somebody else.</>}
              </p>
            </header>
            <div className="booking-main form">
              {book.error && <ProblemNote problem={problemOf(book.error)}><p>Write to us or call {quote.business.phone}. We will find something that fits.</p></ProblemNote>}
              {quote.state === 'quote' && !quote.quote_over
                ? <p><button type="button" className="button" disabled={book.isPending} onClick={() => book.mutate(undefined)}>{book.isPending ? 'One moment' : 'Book this plan'}</button></p>
                : <p><a className="button" href={quote.state === 'quote' ? '/contact' : `/booking/${quote.code}`}>{quote.state === 'quote' ? 'Write to us' : 'Open the booking'}</a></p>}
              <h2>Every line of the price</h2>
              <PriceTable price={quote.plan.price} />
            </div>
            <BesidePlan booking={quote} />
          </div>
        )}
      </Loaded>
    </div>
  )
}
