/** One event: the plan, what is done, and the one next thing to do. */

import { type RefObject, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { post } from '@/api/client'
import { type Booking, type DamageFacts, type NextStep, type PortalEvent, type StepFacts, type StopFacts, dayOf, momentText, windowText } from '@/api/orders'
import { dayText, dollars, longDay, monthDay } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { ProblemNote, problemOf } from '@/components/Notice'
import { OrderBlock } from '@/components/OrderBlock'
import { PlanDrawing, yardOf } from '@/components/PlanDrawing'
import { Thread } from '@/components/Thread'
import { State } from '@/components/State'

import { ContractForm } from './Booking'

type Send = (path: string, body?: unknown) => Promise<unknown>

export function EventPage() {
  const { id = '' } = useParams()
  const found = useRead<PortalEvent>(`/portal/events/${id}`, { every: 20_000 })
  return <div className="paper-page event-page"><Loaded from={found}>{(event) => <Event event={event} />}</Loaded></div>
}

function Event({ event }: { event: PortalEvent }) {
  const go = useNavigate()
  const [window_, setWindow] = useState<'' | 'cancel' | 'sign'>('')
  const sending = useSend(({ path, body }: { path: string; body?: unknown }) => post<{ url?: string }>(`/portal/events/${event.id}${path}`, body ?? {}), (answer) => { if (answer.url) location.assign(answer.url) })
  const send: Send = (path, body) => sending.mutateAsync({ path, body })
  const damages = useRef<HTMLElement>(null)
  const { money, plan } = event

  const act = (action: string) => {
    if (action === 'pay') sending.mutate({ path: '/pay' })
    else if (action === 'cancel') setWindow('cancel')
    else if (action === 'sign') setWindow('sign')
    else if (action === 'damage') damages.current?.scrollIntoView({ block: 'start' })
    else if (action === 'quote') location.assign(`/quote/${event.code}`)
    else go(`/booking/${event.code}`)
  }

  return (
    <>
      <header className="page-head event-head">
        <div>
          <p className="back"><Link to="/portal">All my events</Link></p>
          <h1>{event.title}</h1>
          <p className="lead">{longDay(event.event_date)}{event.address && <>, {event.address}</>}</p>
        </div>
        <Next next={event.next} isBusy={sending.isPending} onAct={act} />
      </header>
      {sending.error && <ProblemNote problem={problemOf(sending.error)} />}
      <Ruler steps={event.steps} />
      <div className="event-sheet">
        <PlanDrawing pieces={plan.document.pieces} models={plan.document.models} yard={yardOf(plan.document)} label={`Plan from above. ${plan.words}`} measures />
        <OrderBlock order={event} plan={plan} second={Number(money.balance) > 0 && event.state !== 'quote' ? { name: 'Open', amount: money.balance } : { name: 'Paid', amount: String(Number(money.paid) - Number(money.refunded)) }} />
      </div>
      <div className="event-columns">
        <div>
          <Payments event={event} isBusy={sending.isPending} onPay={() => act('pay')} />
          {(event.returns.counts.length > 0 || event.returns.damages.length > 0) && <Returned event={event} send={send} refer={damages} />}
          <section>
            <h2>Messages</h2>
            <Thread messages={event.messages} me="customer" other="Foldwell" onSend={(text) => send('/messages', { text })} />
          </section>
        </div>
        <div>
          <OnTheDay event={event} />
          <section>
            <h2>Documents</h2>
            {event.documents.length === 0 && <p>Your contract and invoice appear here after the booking.</p>}
            <ul className="document-list">
              {event.documents.map((document) => (
                <li key={document.file}><a href={`/api/portal/events/${event.id}/documents/${document.file}`}>{document.name}</a>{document.note && <span>{document.note}</span>}</li>
              ))}
            </ul>
          </section>
          <Changes event={event} />
          {event.cancel && (
            <section>
              <h2>If the event does not happen</h2>
              <p>Today you would get {dollars(event.cancel.refund)} back.</p>
              <p><button type="button" className="text-button" onClick={() => setWindow('cancel')}>Cancel this event</button></p>
            </section>
          )}
        </div>
      </div>
      {window_ === 'cancel' && event.cancel && (
        <Dialog title="Cancel this event?" onClose={() => setWindow('')}>
          <p><b>{dollars(event.cancel.refund)} come back to you</b>{Number(event.cancel.kept) > 0 && <>, and we keep {dollars(event.cancel.kept)}</>}. {event.cancel.reason}</p>
          <p>All pieces are free for others at once. This cannot be undone.</p>
          {sending.error && <ProblemNote problem={problemOf(sending.error)} />}
          <div className="dialog-buttons">
            <button type="button" className="button" disabled={sending.isPending} onClick={() => void send('/cancel', { expected_refund: event.cancel!.refund }).then(() => setWindow('')).catch(() => undefined)}>Cancel the event</button>
            <button type="button" className="button button-second" onClick={() => setWindow('')}>Keep it</button>
          </div>
        </Dialog>
      )}
      {window_ === 'sign' && <SignAgain code={event.code} onClose={() => setWindow('')} />}
    </>
  )
}

function Next({ next, isBusy, onAct }: { next: NextStep; isBusy: boolean; onAct: (action: string) => void }) {
  return (
    <section className={`next-step${next.is_urgent ? ' is-urgent' : ''}`} aria-label="Next step">
      <h2>{next.button ? 'Next step' : 'Nothing to do'}</h2>
      <p>{next.text}</p>
      {next.button && <button type="button" className="button" disabled={isBusy} onClick={() => onAct(next.action)}>{next.button}</button>}
    </section>
  )
}

/** The way of the event as a measuring line, from the plan to the final invoice */
function Ruler({ steps }: { steps: StepFacts[] }) {
  const now = steps.findIndex((step) => !step.done)
  return (
    <ol className="ruler" aria-label="What is done">
      {steps.map((step, i) => (
        <li key={step.name} className={step.done ? 'is-done' : i === now ? 'is-now' : ''}>
          <b>{step.name}</b>
          {step.day && <span className="numbers">{monthDay(step.day)}</span>}
          {step.note && <span>{step.note}</span>}
          <span className="hidden">{step.done ? 'done' : 'open'}</span>
        </li>
      ))}
    </ol>
  )
}

function Payments({ event, isBusy, onPay }: { event: PortalEvent; isBusy: boolean; onPay: () => void }) {
  const { money } = event
  const open = Number(money.balance)
  return (
    <section>
      <h2>Payments</h2>
      <p className="lead">{money.words}</p>
      {money.entries.length > 0 && (
        <table className="statement">
          <thead><tr><th scope="col">Day</th><th scope="col">What</th><th scope="col">Amount</th></tr></thead>
          <tbody>
            {money.entries.map((entry) => (
              <tr key={entry.id}>
                <td className="numbers">{dayOf(entry.at)}</td>
                <td>{entry.label}{entry.has_receipt && <> <a href={`/api/portal/events/${event.id}/documents/receipt-${entry.id}.pdf`}>Receipt</a></>}</td>
                <td className="numbers">{dollars(entry.amount)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot><tr><th scope="row" colSpan={2}>{open > 0 ? 'Open' : open < 0 ? 'Comes back to you' : 'Open'}</th><td className="numbers">{dollars(Math.abs(open))}</td></tr></tfoot>
        </table>
      )}
      {open > 0 && ['booked', 'delivered', 'picked_up', 'closed'].includes(event.state) && (
        <p className="pay-rest"><button type="button" className="button" disabled={isBusy} onClick={onPay}>Pay {dollars(open)}</button> <span>Due on {longDay(money.due_on)}</span></p>
      )}
    </section>
  )
}

const DELIVERY = [['loaded', 'Loaded'], ['on_the_way', 'On the way'], ['arrived', 'Arrived'], ['work_done', 'Set up'], ['done', 'Handed over']] as const
const ORDER = ['planned', 'loaded', 'on_the_way', 'arrived', 'work_done', 'done']

function OnTheDay({ event }: { event: PortalEvent }) {
  const { delivery, pickup, photos } = event
  if (!delivery && !pickup) return null
  return (
    <section>
      <h2>Delivery and pickup</h2>
      {delivery && (
        <>
          <p><b>We bring it</b> on {dayText(delivery.day)}, {windowText(delivery.window)}.</p>
          {delivery.state !== 'planned' && (
            <ol className="road">{DELIVERY.map(([state, text]) => <li key={state} className={ORDER.indexOf(delivery.state) >= ORDER.indexOf(state) ? 'is-done' : ''}>{text}</li>)}</ol>
          )}
          {delivery.done_at && <p>{delivery.signed_by ? `Signed by ${delivery.signed_by}` : 'Nobody was there to sign'}, {momentText(delivery.done_at)}.</p>}
        </>
      )}
      {photos.length > 0 && (
        <ul className="photos">{photos.map((photo) => <li key={photo.id}><img src={`/api/portal/files/${photo.id}`} alt={photo.caption || 'The finished place, photographed by our crew'} loading="lazy" /></li>)}</ul>
      )}
      {pickup && <p><b>{pickup.state === 'done' ? 'We picked it up' : 'We pick it up'}</b> on {dayText(pickup.day)}{late(pickup)}.</p>}
    </section>
  )
}

const late = (stop: StopFacts) => (stop.state === 'done' ? '' : stop.window[0] >= 1300 ? ', after 10 pm' : `, ${windowText(stop.window)}`)

function Returned({ event, send, refer }: { event: PortalEvent; send: Send; refer: RefObject<HTMLElement | null> }) {
  const { counts, damages, all_back } = event.returns
  const back = counts.reduce((sum, count) => sum + count.back, 0)
  return (
    <section ref={refer} tabIndex={-1}>
      <h2>What came back</h2>
      <p>{all_back ? `Everything: ${back} pieces, counted in our warehouse.` : `${back} of ${counts.reduce((sum, count) => sum + count.sent, 0)} pieces came back in good order.`}</p>
      {damages.map((damage) => <Damage key={damage.id} damage={damage} send={send} />)}
    </section>
  )
}

const DAMAGE_WORDS: Record<string, string> = { found: 'We are still looking at it.', charged: 'It is on your final invoice.', dropped: 'We do not charge this.', answered: 'Thank you. We look at your answer and write to you.' }

function Damage({ damage, send }: { damage: DamageFacts; send: Send }) {
  const [note, setNote] = useState<string | null>(null)
  const answer = (agrees: boolean) => void send(`/damages/${damage.id}`, { agrees, note: note ?? '' }).catch(() => undefined)
  return (
    <article className="damage">
      {damage.photo && <img src={`/api/portal/files/${damage.photo}`} alt={`Photo: ${damage.text || damage.name}`} />}
      <div>
        <h3>{damage.quantity} × {damage.name}, {damage.kind === 'missing' ? 'missing' : 'damaged'}</h3>
        {damage.text && <p>{damage.text}</p>}
        <p><b>{dollars(damage.amount)}</b>{damage.state !== 'asked' && <> · {DAMAGE_WORDS[damage.state]}</>}</p>
        {damage.note && <p className="fine">You wrote: “{damage.note}”</p>}
        {damage.state === 'asked' && (
          <>
            <p className="fine">Nothing is charged before you have answered{damage.until && `, or until ${dayOf(damage.until)}`}.</p>
            {note !== null && <label className="field"><span>What do you see differently?</span><textarea value={note} maxLength={600} onChange={(event) => setNote(event.target.value)} /></label>}
            <p className="dialog-buttons">
              {note === null
                ? <><button type="button" className="small-button" onClick={() => answer(true)}>That is fine</button><button type="button" className="small-button" onClick={() => setNote('')}>I see it differently</button></>
                : <button type="button" className="small-button" disabled={!note.trim()} onClick={() => answer(false)}>Send my answer</button>}
            </p>
          </>
        )}
      </div>
    </article>
  )
}

const CHANGE_WORDS: Record<string, [tone: 'wait' | 'ok' | 'off', text: string]> = { open: ['wait', 'The office looks at it'], accepted: ['ok', 'Accepted'], refused: ['off', 'Not possible'] }

function Changes({ event }: { event: PortalEvent }) {
  if (!event.can_change && !event.changes.length) return null
  return (
    <section>
      <h2>Change the plan</h2>
      {event.can_change && <p>More guests, another table? Move the pieces on your plan and send us the wish until {monthDay(event.money.due_on)}. Nothing changes before we have answered.</p>}
      {event.changes.map((change) => {
        const [tone, text] = CHANGE_WORDS[change.state] ?? ['off', change.state]
        return (
          <div key={change.id} className="change">
            <State tone={tone}>{text}</State>
            <p>{dollars(change.old_total)} → {dollars(change.new_total)}, sent on {momentText(change.at)}{change.note && <>. “{change.note}”</>}</p>
            {change.answer && <p>Our answer: {change.answer}</p>}
          </div>
        )
      })}
      {event.can_change && <p><Link className="small-button" to={`/portal/events/${event.id}/change`}>{event.changes[0]?.state === 'open' ? 'Change my wish' : 'Change my plan'}</Link></p>}
    </section>
  )
}

function SignAgain({ code, onClose }: { code: string; onClose: () => void }) {
  const booking = useRead<Booking>(`/bookings/${code}`)
  return <Dialog title="Your new contract" className="dialog-wide" onClose={onClose}><Loaded from={booking}>{(facts) => <ContractForm booking={facts} onSigned={onClose} />}</Loaded></Dialog>
}

