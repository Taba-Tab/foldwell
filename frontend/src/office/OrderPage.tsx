/** Everything about one order: what it is, what it needs now, and everything that has happened. */

import { type ReactNode, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'

import type { OfficeOrder } from '@/api/office'
import { momentText } from '@/api/orders'
import { dollars, longDay, monthDay } from '@/api/plans'
import { Loaded, useRead } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'
import { OrderBlock } from '@/components/OrderBlock'
import { PlanDrawing, yardOf } from '@/components/PlanDrawing'
import { State, orderTone } from '@/components/State'
import { Thread } from '@/components/Thread'

import { CancelOrder, Decide, EditContact, HoldPieces, SolvePoint } from './OrderDialogs'
import { Returns, openDamages } from './OrderReturns'
import { History, Items, MoneyAndPapers, Road } from './OrderTabs'
import { PageHead } from './Shell'
import { type OrderAct, useOrderAct } from './order'

export type Window = '' | 'contact' | 'cancel' | 'hold' | 'change' | `point ${number}`

export function OrderPage() {
  const { id = '' } = useParams()
  const found = useRead<OfficeOrder>(`/office/orders/${id}`, { every: 20_000 })
  return <Loaded from={found}>{(order) => <Page key={order.id} order={order} />}</Loaded>
}

function Page({ order }: { order: OfficeOrder }) {
  const [open, setOpen] = useState<Window>('')
  const act = useOrderAct(order.id)
  const { customer, plan, money } = order
  const needs = needsOf(order)
  const close = () => setOpen('')
  const point = open.startsWith('point ') ? order.points.find((one) => one.id === Number(open.slice(6))) : undefined
  const wish = order.changes.find((change) => change.state === 'open')
  const balance = Number(money.balance)
  return (
    <>
      <PageHead
        title={`F-${order.number} ${order.title}`}
        lead={<><State tone={orderTone(order.state, order.needs_person)}>{order.state_words}</State> {longDay(order.event_date)}, {order.guests} guests{customer && `, ${customer.company_name || customer.name}`}</>}
      >
        {order.state === 'quote' && <button type="button" className="button button-second" onClick={() => setOpen('hold')}>Hold the pieces</button>}
        {order.can_change && <Link className="button button-blue" to={`/office/orders/${order.id}/change`}>Change the plan</Link>}
      </PageHead>
      {act.error && <ProblemNote problem={problemOf(act.error)} />}
      {needs.length > 0 && (
        <ul className="needs" id="points" aria-label="What this order needs">
          {needs.map((need) => (
            <li key={need.key} className={need.isUrgent ? 'is-urgent' : ''}>
              <State tone={need.isUrgent ? 'act' : 'wait'}><b>{need.title}</b></State>
              <p>{need.text}</p>
              <div>{need.buttons(act, setOpen)}</div>
            </li>
          ))}
        </ul>
      )}
      <div className="dossier">
        <div className="dossier-side">
          <PlanDrawing pieces={plan.document.pieces} models={plan.document.models} yard={yardOf(plan.document)} label={`Plan from above. ${plan.words}`} />
          <OrderBlock order={order} plan={plan} second={balance > 0 && order.state !== 'quote' ? { name: 'Open', amount: money.balance } : { name: 'Paid', amount: String(Number(money.paid) - Number(money.refunded)) }} />
          <Contact order={order} onEdit={() => setOpen('contact')} />
          {order.cancel && order.state !== 'expired' && <p className="dossier-end"><button type="button" className="text-button" onClick={() => setOpen('cancel')}>{order.state === 'quote' ? 'End this quote' : 'Cancel this order'}</button></p>}
        </div>
        <Folder order={order} act={act} />
      </div>
      {open === 'contact' && <EditContact order={order} onClose={close} />}
      {open === 'cancel' && <CancelOrder order={order} onClose={close} />}
      {open === 'hold' && <HoldPieces order={order} onClose={close} />}
      {open === 'change' && wish && <Decide order={order} wish={wish} onClose={close} />}
      {point && <SolvePoint order={order} point={point} onClose={close} />}
    </>
  )
}

// -------------------------------------------------------------- what this order needs from a person

interface Need { key: string; title: string; text: string; isUrgent: boolean; buttons: (act: OrderAct, open: (window: Window) => void) => ReactNode }

function needsOf(order: OfficeOrder): Need[] {
  const needs: Need[] = []
  const need = (key: string, title: string, text: string, buttons: Need['buttons'], isUrgent = true) => { needs.push({ key, title, text, buttons, isUrgent }) }
  const button = (text: string, path: string) => (act: OrderAct) => <button type="button" className="small-button" disabled={act.isPending} onClick={() => act.mutate({ path })}>{text}</button>
  const paid = dollars(order.cancel?.paid ?? 0)

  if (order.needs_person === 'paid_too_late') {
    need('late', `${paid} paid, but nothing is booked`, 'The payment came after the hold, and something was taken by then. Try again when the pieces are free, change the plan with the customer, or send everything back.', (act, open) => (
      <>{button('Book it now', 'book-again')(act)}<button type="button" className="small-button" onClick={() => open('cancel')}>Send everything back</button></>
    ))
  } else if (order.needs_person === 'paid_after_cancel') {
    need('late', 'Money came for a cancelled order', 'It belongs to the customer.', button('Send it back', 'send-back'))
  } else if (order.needs_person === 'refund_failed') {
    need('late', 'A refund did not arrive', 'The payment provider has sent it back to us.', button('Try it again', 'send-back'))
  }
  for (const point of order.points.filter((one) => !one.is_solved)) {
    need(`point ${point.id}`, POINT_TITLES[point.kind] ?? 'The crew has a problem', `${point.text} (${momentText(point.at)})`, (_, open) => <button type="button" className="small-button" onClick={() => open(`point ${point.id}`)}>Solve it</button>)
  }
  const wish = order.changes.find((change) => change.state === 'open')
  if (wish) {
    const more = Number(wish.new_total) - Number(wish.old_total)
    need('change', 'The customer wants to change the plan', `${more === 0 ? 'The price stays.' : `${dollars(Math.abs(more))} ${more > 0 ? 'more' : 'less'}.`}${wish.note && ` “${wish.note}”`}`, (_, open) => <button type="button" className="small-button" onClick={() => open('change')}>Look and decide</button>)
  }
  for (const stop of order.stops.filter((one) => one.needs_truck)) {
    need(`truck ${stop.id}`, `The ${stop.kind} has no truck`, `Agreed for ${monthDay(stop.day)}.`, () => <Link className="small-button" to={`/office/trucks?day=${stop.day}&stop=${stop.id}`}>Put it on a truck</Link>, false)
  }
  if (order.state === 'booked' && !order.is_signed) {
    need('sign', `Version ${order.version} is not signed`, 'The customer has to read and sign the new plan.', button('Ask for the signature', 'remind'))
  }
  if (order.money.is_overdue) {
    const reminded = order.money.reminded_at ? `The last reminder went out on ${momentText(order.money.reminded_at)}.` : 'Nobody has reminded them yet.'
    need('money', `${dollars(order.money.balance)} are overdue`, `Due since ${monthDay(order.money.due_on)}. ${reminded}`, button('Remind the customer', 'remind'))
  }
  if (order.state === 'picked_up') {
    const waiting = openDamages(order)
    if (!order.returns.counts.length) need('count', 'Back in the warehouse', 'Nothing is counted yet.', () => <Link className="small-button" to="#returns">Count it</Link>, false)
    else if (waiting.length) need('count', waiting.length === 1 ? 'A damage needs a decision' : `${waiting.length} damages need a decision`, waiting.map((damage) => `${damage.quantity} × ${damage.name}`).join(', '), () => <Link className="small-button" to="#returns">Decide</Link>)
    else need('count', 'Counted and decided', 'The final invoice can go out.', button('Close the order', 'close'), false)
  }
  const unread = order.messages.filter((message) => message.author === 'customer' && !message.seen)
  if (unread.length) need('message', unread.length === 1 ? 'A message from the customer' : `${unread.length} messages from the customer`, `“${unread.at(-1)!.text.slice(0, 140)}”`, () => <Link className="small-button" to="#messages">Read and answer</Link>, false)
  if (order.state === 'held' && order.hold) need('hold', `Held until ${momentText(order.hold.until)}`, order.hold.kind === 'office' ? order.hold.reason : 'The customer is on the way through the booking.', () => null, false)
  if (order.state === 'quote' && order.quote_ends_on) need('quote', `Open until ${monthDay(order.quote_ends_on)}`, 'A quote holds nothing. The pieces are free for others until the customer books.', () => null, false)
  return needs
}

const POINT_TITLES: Record<string, string> = {
  nobody: 'Nobody was there', changed_meanwhile: 'Finished work does not fit the new plan', missing: 'The crew is missing something', broken: 'Something is broken',
  place: 'The place is not as planned', late: 'A truck is late',
}

// -------------------------------------------------------------- the customer

function Contact({ order, onEdit }: { order: OfficeOrder; onEdit: () => void }) {
  const { customer, contact } = order
  if (!customer) return <p className="dossier-end">The customer has not given a name yet.</p>
  return (
    <section className="dossier-contact" aria-label="Customer">
      <dl className="plain-facts">
        <div><dt>Customer</dt><dd><Link to={`/office/customers/${customer.id}`}>{customer.name}</Link>{customer.company_name && <><br />{customer.company_name}</>}</dd></div>
        {contact && (
          <div>
            <dt>For this event</dt>
            <dd>{contact.name}{contact.company_name && `, ${contact.company_name}`}<br /><a href={`tel:${contact.phone.replace(/[^+\d]/g, '')}`}>{contact.phone}</a><span className="line fine">Typed with the booking. We know this email with other details.</span></dd>
          </div>
        )}
        <div><dt>Phone</dt><dd>{customer.phone ? <a href={`tel:${customer.phone.replace(/[^+\d]/g, '')}`}>{customer.phone}</a> : 'None yet'}</dd></div>
        <div><dt>Email</dt><dd>{customer.email}</dd></div>
        <div><dt>Place</dt><dd>{order.address || 'No address yet'}, on {order.ground}</dd></div>
        {order.place_notes.length > 0 && <div><dt>For the crew</dt><dd>{order.place_notes.map((note) => <span key={note} className="line">{note}</span>)}</dd></div>}
        {customer.note && <div><dt>Note</dt><dd>{customer.note}</dd></div>}
      </dl>
      {order.state !== 'closed' && order.state !== 'cancelled' && <p><button type="button" className="text-button" onClick={onEdit}>Edit these details</button></p>}
    </section>
  )
}

// -------------------------------------------------------------- the folder with its tabs. Each tab has an address, so a link can open it.

const TABS = [['items', 'Items'], ['money', 'Money and papers'], ['road', 'Delivery and pickup'], ['returns', 'Returns'], ['messages', 'Messages'], ['history', 'History']] as const
const SAME: Record<string, string> = { documents: 'money', points: 'items', change: 'items' }

function Folder({ order, act }: { order: OfficeOrder; act: OrderAct }) {
  const { hash, search } = useLocation()
  const go = useNavigate()
  const asked = hash.slice(1)
  const tab = TABS.find(([name]) => name === (SAME[asked] ?? asked))?.[0] ?? 'items'
  const unread = order.messages.some((message) => message.author === 'customer' && !message.seen)
  useEffect(() => {
    // Whoever opens the messages has read them.
    if (tab === 'messages' && unread) act.mutate({ path: 'seen' })
  }, [tab, unread])
  const names: Partial<Record<(typeof TABS)[number][0], string>> = { messages: order.messages.length ? `Messages ${order.messages.length}` : 'Messages' }
  return (
    <div className="folder">
      <nav className="tabs" aria-label="Parts of this order">
        {TABS.map(([name, text]) => (
          <a key={name} href={`#${name}`} aria-current={tab === name ? 'true' : undefined} onClick={(event) => { event.preventDefault(); go({ search, hash: name }, { replace: true, preventScrollReset: true }) }}>{names[name] ?? text}</a>
        ))}
      </nav>
      <div className="folder-page">
        {tab === 'items' && <Items order={order} />}
        {tab === 'money' && <MoneyAndPapers order={order} act={act} />}
        {tab === 'road' && <Road order={order} />}
        {tab === 'returns' && <Returns order={order} act={act} />}
        {tab === 'messages' && <Thread messages={order.messages} me="office" other={order.customer?.name ?? 'The customer'} onSend={(text) => act.mutateAsync({ path: 'messages', body: { text } })} />}
        {tab === 'history' && <History order={order} act={act} />}
      </div>
    </div>
  )
}
