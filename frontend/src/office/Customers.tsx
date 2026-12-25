/** The people we work for: a list with their events and their money, and one page for each of them. */

import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { put } from '@/api/client'
import type { CustomerDetail, CustomerPage } from '@/api/company'
import { plainDay } from '@/api/office'
import { dayOf, momentText } from '@/api/orders'
import { dollars } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Area, Input, Select, useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'
import { State } from '@/components/State'

import { messageTone } from './Inbox'
import { OrderTable } from './Orders'
import { PageHead, Pages } from './Shell'
import { Chips, NothingFits, Picker, SearchField, useFilters } from './filters'
import { HistoryList } from './history'
import { SaveBar, useChanges } from './saving'

const KINDS = [['', 'All'], ['family', 'Families'], ['company', 'Companies'], ['school', 'Schools'], ['planner', 'Planners'], ['open', 'With an open balance']] as const
const SORTS = [['', 'By name'], ['last', 'Latest event first'], ['total', 'Most booked first'], ['open', 'Largest open balance first']] as const

export function Customers() {
  const { values: { text, kind, sort }, query, ask, clear } = useFilters('text', 'kind', 'sort')
  const found = useRead<CustomerPage>(`/office/customers?${query}`, { keeps: true })
  return (
    <>
      <PageHead title="Customers" />
      <div className="filters">
        <SearchField label="Search customers" placeholder="Name, company, email or phone" value={text} onSearch={(next) => ask({ text: next })} />
        <Picker label="Order" value={sort} options={SORTS} onChoose={(next) => ask({ sort: next })} />
        <Chips label="Kind of customer" value={kind} options={KINDS} onChoose={(next) => ask({ kind: next })} />
      </div>
      <Loaded from={found}>
        {(answer) => (
          <>
            {answer.count > 0 ? <CustomerTable customers={answer.customers} /> : <NothingFits onClear={clear}>Nobody fits. Try another word.</NothingFits>}
            <Pages page={answer.page} pages={answer.pages} onPage={(next) => ask({ page: String(next) })} />
          </>
        )}
      </Loaded>
    </>
  )
}

const CustomerTable = ({ customers }: { customers: CustomerPage['customers'] }) => (
  <table className="list-table customer-table">
    <thead><tr><th scope="col">Customer</th><th scope="col">Contact</th><th scope="col" className="is-number">Events</th><th scope="col">Latest event</th><th scope="col" className="is-number">Booked so far</th><th scope="col" className="is-number">Open</th></tr></thead>
    <tbody>
      {customers.map((one) => (
        <tr key={one.id}>
          <th scope="row"><Link to={`/office/customers/${one.id}`}>{one.name}</Link>{one.company_name && <span>{one.company_name}</span>}</th>
          <td data-name="Contact">{one.phone && <a href={telephone(one.phone)}>{one.phone}</a>}<span className="fine">{one.email}</span></td>
          <td data-name="Events" className="is-number">{one.events || ''}</td>
          <td data-name="Latest event" className="numbers">{one.last ? plainDay(one.last) : 'None yet'}</td>
          <td data-name="Total" className="is-number">{Number(one.total) === 0 ? '' : dollars(one.total)}</td>
          <td data-name="Open" className="is-number">{Number(one.open) === 0 ? '' : dollars(one.open)}</td>
        </tr>
      ))}
    </tbody>
  </table>
)

const telephone = (phone: string) => `tel:${phone.replace(/[^+\d]/g, '')}`

export function Customer() {
  const { id } = useParams()
  const found = useRead<CustomerDetail>(`/office/customers/${id}`)
  return <Loaded from={found}>{(customer) => <CustomerFile customer={customer} />}</Loaded>
}

function CustomerFile({ customer }: { customer: CustomerDetail }) {
  const [said, setSaid] = useState('')
  const lead = <>{customer.company_name && <span>{customer.company_name}</span>}<span>Customer since {dayOf(customer.since)}</span></>
  return (
    <>
      <PageHead title={customer.name} lead={lead}><Link className="button button-blue" to={`/office/quote?customer=${customer.id}`}>New quote for them</Link></PageHead>
      <div className="item-page customer-page">
        <div className="customer-work">
          <section aria-labelledby="events">
            <h2 id="events">Events</h2>
            {customer.orders.length ? <OrderTable orders={customer.orders} isOneCustomer /> : <p className="empty">No event yet.</p>}
          </section>
          {customer.messages.length > 0 && (
            <section aria-labelledby="letters">
              <h2 id="letters">Messages</h2>
              <ul className="inbox-list">
                {customer.messages.map((message) => (
                  <li key={message.id}>
                    <p className="numbers">{momentText(message.received_at)}</p>
                    <div>
                      <h3><Link to={`/office/inbox/${message.id}`}>{message.title}</Link></h3>
                      <p className="letter-start" lang={message.language}>{message.start}</p>
                    </div>
                    <State tone={messageTone(message)}>{message.state_words}</State>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {customer.history.length > 0 && <section aria-labelledby="changes"><h2 id="changes">Changes</h2><HistoryList lines={customer.history} /></section>}
        </div>
        <aside><Contact key={JSON.stringify(customer)} customer={customer} said={said} onSaved={() => setSaid('Saved.')} /></aside>
      </div>
    </>
  )
}

function Contact({ customer, said, onSaved }: { customer: CustomerDetail; said: string; onSaved: () => void }) {
  const changes = useChanges()
  const saving = useSend((body: object) => put<CustomerDetail>(`/office/customers/${customer.id}`, body), onSaved)
  const { form, errors, problem, isBusy } = useForm(async (values) => { await saving.mutateAsync(Object.fromEntries(values)) })
  return (
    <form className="form contact-form" aria-label="Contact" {...form} {...changes.form}>
      <h2>Contact</h2>
      {problem && <ProblemNote problem={problem} />}
      <Input label="Name" name="name" errors={errors} defaultValue={customer.name} required minLength={2} maxLength={120} />
      <Input label="Company or school" name="company_name" errors={errors} defaultValue={customer.company_name} maxLength={120} isOptional />
      <Input label="Email" name="email" type="email" errors={errors} defaultValue={customer.email} required maxLength={200} help="The customer signs in with it. A new address ends every open sign-in with the old one." />
      <Input label="Phone" name="phone" type="tel" errors={errors} defaultValue={customer.phone} maxLength={40} pattern="[0-9+\(\) .\-x]{7,40}" data-wrong="At least seven digits, for example (619) 555-0142." isOptional />
      <div className="two-fields">
        <Select label="Kind" name="kind" errors={errors} defaultValue={customer.kind} options={customer.choices.kinds} />
        <Select label="Writes in" name="language" errors={errors} defaultValue={customer.language} options={customer.choices.languages} />
      </div>
      <Area label="Note for the team" name="note" errors={errors} defaultValue={customer.note} rows={3} data-most={1000} help="Only the office reads this." isOptional />
      <SaveBar count={changes.count} isBusy={isBusy} said={said} />
    </form>
  )
}
