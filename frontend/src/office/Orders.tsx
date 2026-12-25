/** All orders, found by a number, a name or a place. The filters stand in the address, so the back button keeps them. */

import { type FormEvent, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { type Listed, type OrderPage, plainDay } from '@/api/office'
import { dollars } from '@/api/plans'
import { Loaded, useRead } from '@/components/data'
import { State, orderTone } from '@/components/State'

import { PageHead, Pages } from './Shell'

const STATES = [['', 'All'], ['open', 'Open'], ['quote', 'Quotes'], ['booked', 'Booked'], ['out', 'Out'], ['closed', 'Closed'], ['ended', 'Ended'], ['overdue', 'Overdue'], ['person', 'Needs a person']] as const
const TIMES = [['', 'Newest first'], ['coming', 'Coming events'], ['past', 'Past events']] as const

export function Orders() {
  const [asked, setAsked] = useSearchParams()
  const [state, when, text, page] = [asked.get('state') ?? '', asked.get('when') ?? '', asked.get('text') ?? '', Number(asked.get('page') ?? 1)]
  const [typed, setTyped] = useState(text)
  useEffect(() => setTyped(text), [text])
  const query = new URLSearchParams({ state, when, text, page: String(page) })
  const found = useRead<OrderPage>(`/office/orders?${query}`, { keeps: true })

  function ask(changes: Record<string, string>): void {
    const next = new URLSearchParams(asked)
    for (const [name, value] of Object.entries({ page: '', ...changes })) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    setAsked(next, { replace: 'text' in changes })
  }
  const search = (event: FormEvent) => { event.preventDefault(); ask({ text: typed.trim() }) }
  return (
    <>
      <PageHead title="Orders"><Link className="button button-blue" to="/office/quote">New quote</Link></PageHead>
      <div className="filters">
        <form role="search" onSubmit={search}>
          <label className="hidden" htmlFor="order-search">Search orders</label>
          <input id="order-search" type="search" value={typed} placeholder="Number, name, email or place" onChange={(event) => { setTyped(event.target.value); if (!event.target.value) ask({ text: '' }) }} />
          <button className="small-button">Search</button>
        </form>
        <label>Order <select value={when} onChange={(event) => ask({ when: event.target.value })}>{TIMES.map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select></label>
        <div className="chips" role="group" aria-label="State">
          {STATES.map(([value, name]) => <button key={value} type="button" aria-pressed={state === value} onClick={() => ask({ state: value })}>{name}</button>)}
        </div>
      </div>
      <Loaded from={found}>
        {(answer) => (
          <>
            <OrderTable orders={answer.orders} />
            {answer.count === 0 && <p className="empty">No order fits. Try another word, or <button type="button" className="text-button" onClick={() => setAsked({})}>show all orders</button>.</p>}
            <Pages page={answer.page} pages={answer.pages} onPage={(next) => ask({ page: String(next) })} />
          </>
        )}
      </Loaded>
    </>
  )
}

export function OrderTable({ orders }: { orders: Listed[] }) {
  if (!orders.length) return null
  return (
    <table className="list-table">
      <thead><tr><th scope="col">Order</th><th scope="col">Event</th><th scope="col">Day</th><th scope="col" className="is-number">Guests</th><th scope="col">State</th><th scope="col" className="is-number">Total</th><th scope="col" className="is-number">Open</th></tr></thead>
      <tbody>
        {orders.map((order) => (
          <tr key={order.id}>
            <td data-name="Order" className="numbers">F-{order.number}</td>
            <th scope="row"><Link to={`/office/orders/${order.id}`}>{order.title}</Link><span>{order.customer || 'No name yet'}</span></th>
            <td data-name="Day" className="numbers">{plainDay(order.event_date)}</td>
            <td data-name="Guests" className="is-number">{order.guests}</td>
            <td data-name="State"><State tone={orderTone(order.state, order.needs_person)}>{order.needs_person ? 'Needs a person' : order.state_words}</State></td>
            <td data-name="Total" className="is-number">{dollars(order.total)}</td>
            {Number(order.balance) < 0
              ? <td data-name="Too much" className="is-number">{dollars(-Number(order.balance))}<span className="overdue">too much</span></td>
              : <td data-name="Open" className="is-number">{Number(order.balance) === 0 ? '' : dollars(order.balance)}{order.is_overdue && <span className="overdue">overdue</span>}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
