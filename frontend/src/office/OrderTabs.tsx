/** The quiet parts of an order: items with their price, money and papers, the two stops, and the history. */

import { type FormEvent, useState } from 'react'
import { Link } from 'react-router'

import type { OfficeOrder, OrderStop } from '@/api/office'
import { type PlanFacts, dayOf, momentText, windowText } from '@/api/orders'
import { dollars, longDay } from '@/api/plans'
import { Loaded, useRead } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { PlanDrawing } from '@/components/PlanDrawing'
import { PriceTable } from '@/components/PriceTable'
import { SignaturePicture } from '@/components/Signature'
import { State } from '@/components/State'

import { SendMoney } from './OrderDialogs'
import type { OrderAct } from './order'
import { stopTone } from './stops'

export function Items({ order }: { order: OfficeOrder }) {
  const { discount, plan } = order
  return (
    <>
      <p className="folder-lead">{plan.words}</p>
      {Number(discount.percent) > 0 && <p className="notice">Discount of {Number(discount.percent)}%: {discount.reason}</p>}
      <PriceTable price={plan.price} />
    </>
  )
}

// -------------------------------------------------------------- money and papers

export function MoneyAndPapers({ order, act }: { order: OfficeOrder; act: OrderAct }) {
  const [isSending, setSending] = useState(false)
  const { money } = order
  const balance = Number(money.balance)
  return (
    <>
      <section>
        <h2>The ledger</h2>
        {money.entries.length === 0 ? <p>Nothing is charged before the order is booked.</p> : (
          <table className="statement">
            <thead><tr><th scope="col">When</th><th scope="col">What</th><th scope="col">Reference</th><th scope="col">Amount</th></tr></thead>
            <tbody>
              {money.entries.map((entry) => (
                <tr key={entry.id} className={`entry-${entry.kind}`}>
                  <td>{momentText(entry.at)}</td>
                  <td>{entry.label}{entry.corrects && <small>Corrects entry {entry.corrects}</small>}</td>
                  <td className="reference">{entry.reference}</td>
                  <td>{dollars(entry.amount)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot><tr><th scope="row" colSpan={3}>{balance < 0 ? 'We owe the customer' : 'The customer owes'}</th><td>{dollars(Math.abs(balance))}</td></tr></tfoot>
          </table>
        )}
        <p className="dialog-buttons">
          {balance > 0 && <button type="button" className="small-button" disabled={act.isPending} onClick={() => act.mutate({ path: 'remind' })}>Remind the customer</button>}
          {Number(money.can_refund) > 0 && <button type="button" className="small-button" onClick={() => setSending(true)}>Send money back</button>}
          {balance > 0 && <span className="fine">{money.is_overdue ? 'Overdue since' : 'Due on'} {longDay(money.due_on)}</span>}
        </p>
      </section>
      <section>
        <h2>Papers</h2>
        {order.documents.length === 0 && <p>The first paper is the contract. It appears when the customer signs.</p>}
        <ul className="paper-list">
          {order.documents.map((document) => (
            <li key={document.file}><a href={`/api/office/orders/${order.id}/documents/${document.file}`} target="_blank" rel="noreferrer">{document.name}</a>{document.note && <span>{document.note}</span>}</li>
          ))}
        </ul>
      </section>
      {isSending && <SendMoney order={order} onClose={() => setSending(false)} />}
    </>
  )
}

// -------------------------------------------------------------- delivery and pickup

export function Road({ order }: { order: OfficeOrder }) {
  if (!order.stops.length) return <p>Delivery and pickup appear here when the order is booked.</p>
  return <>{order.stops.map((stop) => <Stop key={stop.id} stop={stop} />)}<Photos order={order} /></>
}

function Stop({ stop }: { stop: OrderStop }) {
  return (
    <section className="order-stop">
      <header>
        <h2>{stop.kind === 'delivery' ? 'Delivery' : 'Pickup'}</h2>
        <State tone={stopTone(stop)}>{stop.state_words}</State>
      </header>
      <dl className="plain-facts">
        <div><dt>When</dt><dd>{longDay(stop.day)}, {windowText(stop.window)}{stop.is_exact && ', at an exact time'}</dd></div>
        <div><dt>Truck</dt><dd>{stop.truck ? `${stop.truck}, ${stop.crew.join(' and ') || 'nobody on it yet'}` : 'Not on a truck yet'} <Link to={`/office/trucks?day=${stop.day}&stop=${stop.id}`}>Open the board</Link></dd></div>
        <div><dt>Load</dt><dd>{stop.pieces} pieces, {stop.volume.toLocaleString('en-US')} cu ft, {stop.weight.toLocaleString('en-US')} lb</dd></div>
        {stop.done_at && <div><dt>Finished</dt><dd>{momentText(stop.done_at)}{stop.signed_by ? `, signed by ${stop.signed_by}` : ', nobody signed'}</dd></div>}
      </dl>
      {stop.signature.length > 0 && <SignaturePicture lines={stop.signature} label={`Signature of ${stop.signed_by}`} />}
    </section>
  )
}

function Photos({ order }: { order: OfficeOrder }) {
  if (!order.photos.length) return null
  return (
    <section>
      <h2>Photos</h2>
      <ul className="photos">
        {order.photos.map((photo) => (
          <li key={photo.id}><a href={`/api/office/files/${photo.id}`} target="_blank" rel="noreferrer"><img src={`/api/office/files/${photo.id}`} alt={photo.caption || PURPOSES[photo.purpose] || 'Photo of the crew'} loading="lazy" /></a><p className="fine">{photo.caption || PURPOSES[photo.purpose]}, {momentText(photo.at)}</p></li>
        ))}
      </ul>
    </section>
  )
}
const PURPOSES: Record<string, string> = { setup: 'The finished place', damage: 'Damage', nobody: 'Nobody was there', problem: 'A problem on the road' }

// -------------------------------------------------------------- history and older versions

export function History({ order, act }: { order: OfficeOrder; act: OrderAct }) {
  const [text, setText] = useState('')
  const [shown, setShown] = useState<number | null>(null)
  const add = (event: FormEvent) => {
    event.preventDefault()
    if (text.trim()) act.mutate({ path: 'notes', body: { text: text.trim() } }, { onSuccess: () => setText('') })
  }
  return (
    <>
      <section>
        <h2>Versions of the plan</h2>
        <table className="statement">
          <thead><tr><th scope="col">Version</th><th scope="col">Why</th><th scope="col">Total</th></tr></thead>
          <tbody>
            {order.versions.map((version) => (
              <tr key={version.number}>
                <td><button type="button" className="text-button" onClick={() => setShown(version.number)}>Version {version.number}</button></td>
                <td>{version.reason || 'First plan'}<small>{version.by || 'Customer'}, {momentText(version.at)}</small></td>
                <td>{dollars(version.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2>What has happened</h2>
        <form className="note-form" onSubmit={add}>
          <label className="field"><span>A note for colleagues. The customer never sees it.</span><input value={text} maxLength={1000} onChange={(event) => setText(event.target.value)} /></label>
          <button className="small-button" disabled={!text.trim() || act.isPending}>Add the note</button>
        </form>
        <ol className="history">
          {order.history.map((line) => (
            <li key={line.id}>
              <span className="numbers">{momentText(line.at)}</span>
              <p><b>{line.actor}</b> {line.action === 'note' ? <>wrote: “{line.new}”</> : <><span className="action">{line.action}</span>{line.old && line.new ? <>: <del>{line.old}</del> → {line.new}</> : (line.new || line.old) && `: ${line.new || line.old}`}</>}</p>
            </li>
          ))}
        </ol>
      </section>
      {shown !== null && <OldVersion order={order} number={shown} onClose={() => setShown(null)} />}
    </>
  )
}

function OldVersion({ order, number, onClose }: { order: OfficeOrder; number: number; onClose: () => void }) {
  const found = useRead<PlanFacts>(`/office/orders/${order.id}/versions/${number}`)
  const facts = order.versions.find((version) => version.number === number)!
  return (
    <Dialog title={`Version ${number}, ${dayOf(facts.at)}`} className="dialog-wide" onClose={onClose}>
      <Loaded from={found}>
        {(plan) => (
          <div className="old-version">
            <PlanDrawing pieces={plan.document.pieces} models={plan.document.models} label={`Plan from above. ${plan.words}`} measures />
            <PriceTable price={plan.price} />
          </div>
        )}
      </Loaded>
    </Dialog>
  )
}
