/** All orders, found by a number, a name or a place. */

import { Link } from 'react-router'

import { type Listed, type OrderPage, plainDay } from '@/api/office'
import { dollars } from '@/api/plans'
import { Loaded, useRead } from '@/components/data'
import { State, orderTone } from '@/components/State'

import { PageHead, Pages } from './Shell'
import { Chips, NothingFits, Picker, SearchField, useFilters } from './filters'

const STATES = [['', 'All'], ['open', 'Open'], ['quote', 'Quotes'], ['booked', 'Booked'], ['out', 'Out'], ['closed', 'Closed'], ['ended', 'Ended'], ['overdue', 'Overdue'], ['person', 'Needs a person']] as const
const TIMES = [['', 'Newest first'], ['coming', 'Coming events'], ['past', 'Past events']] as const

export function Orders() {
  const { values: { state, when, text }, query, ask, clear } = useFilters('state', 'when', 'text')
  const found = useRead<OrderPage>(`/office/orders?${query}`, { keeps: true })
  return (
    <>
      <PageHead title="Orders"><Link className="button button-blue" to="/office/quote">New quote</Link></PageHead>
      <div className="filters">
        <SearchField label="Search orders" placeholder="Number, name, email or place" value={text} onSearch={(next) => ask({ text: next })} />
        <Picker label="Order" value={when} options={TIMES} onChoose={(next) => ask({ when: next })} />
        <Chips label="State" value={state} options={STATES} onChoose={(next) => ask({ state: next })} />
      </div>
      <Loaded from={found}>
        {(answer) => (
          <>
            {answer.count > 0 ? <OrderTable orders={answer.orders} /> : <NothingFits onClear={clear}>No order fits. Try another word.</NothingFits>}
            <Pages page={answer.page} pages={answer.pages} onPage={(next) => ask({ page: String(next) })} />
          </>
        )}
      </Loaded>
    </>
  )
}

export function OrderTable({ orders, isOneCustomer = false }: { orders: Listed[]; isOneCustomer?: boolean }) {
  if (!orders.length) return null
  return (
    <table className="list-table">
      <thead><tr><th scope="col">Order</th><th scope="col">Event</th><th scope="col">Day</th><th scope="col" className="is-number">Guests</th><th scope="col">State</th><th scope="col" className="is-number">Total</th><th scope="col" className="is-number">Open</th></tr></thead>
      <tbody>
        {orders.map((order) => (
          <tr key={order.id}>
            <td data-name="Order" className="numbers">F-{order.number}</td>
            <th scope="row"><Link to={`/office/orders/${order.id}`}>{order.title}</Link>{!isOneCustomer && <span>{order.customer || 'No name yet'}</span>}</th>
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
