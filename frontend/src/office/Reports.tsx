/** The numbers of the company for its owner. All money comes from the ledger, so it adds up to what every order says. */

import { useState } from 'react'
import { Link } from 'react-router'

import { download } from '@/api/client'
import type { MonthOfMoney, ReportFacts } from '@/api/company'
import { plainDay } from '@/api/office'
import { dollars, roundDollars } from '@/api/plans'
import { Columns } from '@/components/Columns'
import { Loaded, useRead } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State } from '@/components/State'
import './reports.css'

import { PageHead } from './Shell'
import { Chips, useFilters } from './filters'

const PERIODS = [['3', '3 months'], ['', '6 months'], ['12', '12 months']] as const
const LISTS = [['orders', 'Orders'], ['payments', 'Payments'], ['customers', 'Customers']] as const
const FIRST_ITEMS = 10
const count = (number: number, one: string, many = `${one}s`) => `${number} ${number === 1 ? one : many}`

export function Reports() {
  const { values: { months }, ask } = useFilters('months')
  const found = useRead<ReportFacts>(`/office/reports?months=${PERIODS.some(([key]) => key && key === months) ? months : 6}`, { keeps: true })
  return (
    <>
      <PageHead title="Reports" lead="What was booked, what came in, what is always out, and what was missing." />
      <Loaded from={found}>
        {(report) => (
          <>
            <Now money={report.money} open={report.open} />
            <div className="filters"><Chips label="How far back" value={months} options={PERIODS} onChoose={(next) => ask({ months: next })} /></div>
            <div className="report-parts">
              <Money money={report.money} />
              <OpenMoney open={report.open} />
              <Busy busy={report.busy} />
              <Refused refused={report.refused} />
            </div>
            <Lists />
          </>
        )}
      </Loaded>
    </>
  )
}

/** Today, in four numbers. */
function Now({ money, open }: { money: MonthOfMoney[]; open: ReportFacts['open'] }) {
  const month = money.at(-1)!
  const before = money.at(-2)
  const name = (one: MonthOfMoney) => one.name.split(' ')[0]
  const overdue = open.parts.find((part) => part.key === 'overdue')
  return (
    <dl className="title-block report-now">
      <div className="cell"><dt>Booked in {name(month)} so far</dt><dd>{roundDollars(month.booked)}</dd>{before && <dd className="fine">All of {name(before)}: {roundDollars(before.booked)}</dd>}</div>
      <div className="cell"><dt>Paid in {name(month)} so far</dt><dd>{roundDollars(month.paid)}</dd>{before && <dd className="fine">All of {name(before)}: {roundDollars(before.paid)}</dd>}</div>
      <div className="cell">
        <dt>Still open today</dt><dd>{roundDollars(open.total)}</dd>
        <dd className="fine">{open.orders ? `In ${count(open.orders, 'order')}` : 'Everybody has paid'}{open.too_much_orders > 0 && <>. <Link to="/office/orders?state=person">We owe {dollars(open.too_much)}</Link></>}</dd>
      </div>
      <div className="cell">
        <dt>Overdue</dt><dd>{overdue ? dollars(overdue.amount) : '$0'}</dd>
        <dd className="fine">{overdue ? <State tone="act"><Link to="/office/orders?state=overdue">{count(overdue.orders, 'order')}</Link></State> : <State tone="ok">Nothing is late</State>}</dd>
      </div>
    </dl>
  )
}

function Money({ money }: { money: MonthOfMoney[] }) {
  const [asTable, setAsTable] = useState(false)
  const groups = money.map(({ month, name, orders }, index) => {
    const [word, year] = name.split(' ') as [string, string]
    return { key: month, name, short: word.slice(0, 3), below: index === 0 || word === 'January' ? year : '', note: orders ? `${count(orders, 'order')} booked` : 'No order booked' }
  })
  return (
    <section aria-labelledby="report-money">
      <header className="report-head">
        <h2 id="report-money">Booked and paid</h2>
        <span className="switch" role="group" aria-label="Form of the numbers">
          <button type="button" aria-pressed={!asTable} onClick={() => setAsTable(false)}>As a chart</button>
          <button type="button" aria-pressed={asTable} onClick={() => setAsTable(true)}>As a table</button>
        </span>
      </header>
      {asTable ? (
        <table className="list-table money-table">
          <thead><tr><th scope="col">Month</th><th scope="col" className="is-number">Orders</th><th scope="col" className="is-number">Booked</th><th scope="col" className="is-number">Paid</th></tr></thead>
          <tbody>
            {money.map((one) => <tr key={one.month}><th scope="row">{one.name}</th><td data-name="Orders" className="is-number">{one.orders}</td><td data-name="Booked" className="is-number">{dollars(one.booked)}</td><td data-name="Paid" className="is-number">{dollars(one.paid)}</td></tr>)}
          </tbody>
        </table>
      ) : <Columns label="Booked and paid for each month" groups={groups} series={[{ name: 'Booked', values: money.map((one) => Number(one.booked)) }, { name: 'Paid', values: money.map((one) => Number(one.paid)) }]} />}
      <p className="fine">Booked is the price of all new orders, with every change, damage and cancellation in the month in which it happened. Paid is what came in, without what went back.</p>
    </section>
  )
}

/** The longest bar is the largest amount. All bars start at the same line, so they can be compared. */
function OpenMoney({ open }: { open: ReportFacts['open'] }) {
  const most = Math.max(...open.parts.map((part) => Number(part.amount)))
  return (
    <section aria-labelledby="report-open">
      <header className="report-head"><h2 id="report-open">Open today, by the month it is due</h2></header>
      {open.parts.length === 0 ? <p className="empty">Everybody has paid.</p> : (
        <table className="bar-table">
          <thead className="hidden"><tr><th scope="col">Due in</th><th scope="col">Amount</th><th scope="col">Orders</th></tr></thead>
          <tbody>
            {open.parts.map((part) => (
              <tr key={part.key}>
                <th scope="row">{part.key === 'overdue' ? <State tone="act">Overdue</State> : part.name}</th>
                <td><i style={{ width: `${(Number(part.amount) / most) * 100}%` }} /><b>{roundDollars(part.amount)}</b></td>
                <td>{count(part.orders, 'order')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

function Busy({ busy }: { busy: ReportFacts['busy'] }) {
  const [order, setOrder] = useState('')
  const [isLong, setLong] = useState(false)
  const items = order ? busy.items.toReversed() : busy.items
  return (
    <section aria-labelledby="report-busy">
      <header className="report-head">
        <h2 id="report-busy">How busy everything is</h2>
        <Chips label="Order of the items" value={order} options={[['', 'Busiest first'], ['quiet', 'Quietest first']]} onChoose={setOrder} />
      </header>
      {busy.saturdays === 0 ? <p className="empty">There has been no Saturday with an event yet.</p> : (
        <>
          <p className="fine">How many of your pieces were out on an average Saturday. Counted on {count(busy.saturdays, 'Saturday')} since {plainDay(busy.from)}.</p>
          <table className="list-table busy-table">
            <thead><tr><th scope="col">Item</th><th scope="col">Out on a Saturday</th><th scope="col" className="is-number">Days with nothing left</th></tr></thead>
            <tbody>
              {items.slice(0, isLong ? undefined : FIRST_ITEMS).map((item) => (
                <tr key={item.code}>
                  <th scope="row"><Link to={`/office/catalog/${item.code}`}>{item.name}</Link></th>
                  <td data-name="Out"><span className="busy-bar"><i style={{ width: `${item.percent}%` }} /></span><b className="numbers">{item.percent}%</b></td>
                  <td data-name="Full" className="is-number">{item.full_days || ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {busy.items.length > FIRST_ITEMS && <button type="button" className="small-button" aria-expanded={isLong} onClick={() => setLong(!isLong)}>{isLong ? 'Show fewer' : `Show all ${busy.items.length} items`}</button>}
        </>
      )}
    </section>
  )
}

function Refused({ refused }: { refused: ReportFacts['refused'] }) {
  return (
    <section aria-labelledby="report-refused">
      <header className="report-head"><h2 id="report-refused">Wishes we had to refuse</h2></header>
      {refused.length === 0 ? <p className="empty">Nothing was refused in this time.</p> : (
        <>
          <p className="fine">What to buy next, maybe. Counted when somebody pressed &ldquo;Book this plan&rdquo; and something was already taken.</p>
          <table className="list-table refused-table">
            <thead><tr><th scope="col">Item</th><th scope="col">Asked for</th><th scope="col" className="is-number">Rent missed</th><th scope="col" className="is-number">Buying more</th></tr></thead>
            <tbody>
              {refused.map((wish) => (
                <tr key={wish.code}>
                  <th scope="row"><Link to={`/office/catalog/${wish.code}`}>{wish.name}</Link></th>
                  <td data-name="Asked">{wish.tries === 1 ? 'Once' : `${wish.tries} times`}, {count(wish.days, 'day')}</td>
                  <td data-name="Missed" className="is-number">{roundDollars(wish.lost)}</td>
                  <td data-name="Buying" className="is-number">{roundDollars(wish.cost)}<span className="fine">for {wish.short}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="fine">Two tries for the same day count as one missed rent. Without delivery and tax, at the prices of today.</p>
        </>
      )}
    </section>
  )
}

function Lists() {
  const [problem, setProblem] = useState<ReturnType<typeof problemOf> | null>(null)
  const take = (name: string) => download(`/office/exports/${name}`, {}, `foldwell-${name}.csv`).then(() => setProblem(null), (error) => setProblem(problemOf(error)))
  return (
    <section className="report-lists" aria-labelledby="report-lists">
      <h2 id="report-lists">Take the numbers with you</h2>
      <p>Three complete lists for Excel, Google Sheets or your bookkeeper. They hold names and addresses, so every download is written into the <Link to="/office/activity?area=export">activity</Link>.</p>
      <div className="dialog-buttons">{LISTS.map(([name, title]) => <button key={name} type="button" className="small-button" onClick={() => void take(name)}>{title}</button>)}</div>
      {problem && <ProblemNote problem={problem} />}
    </section>
  )
}
