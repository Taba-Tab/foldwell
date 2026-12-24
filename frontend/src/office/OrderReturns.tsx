/** What came back: counting, damage with its price and photo, and the final invoice. Nothing is charged before the office says so. */

import { type FormEvent, useState } from 'react'

import { send as request } from '@/api/client'
import type { OfficeOrder } from '@/api/office'
import { type DamageFacts, dayOf } from '@/api/orders'
import { smallPhoto } from '@/api/photos'
import { dollars } from '@/api/plans'
import { useSend } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State, type Tone } from '@/components/State'

import { Losing, type OrderAct } from './order'

const WAITING = ['found', 'asked', 'answered']
export const openDamages = (order: OfficeOrder) => order.returns.damages.filter((damage) => WAITING.includes(damage.state))

export function Returns({ order, act }: { order: OfficeOrder; act: OrderAct }) {
  const { counts, damages, all_back } = order.returns
  if (order.state !== 'picked_up' && !counts.length) return <p>The warehouse counts here what came back, after the pickup{order.stops.length > 0 && ' has arrived'}.</p>
  const isOpen = order.state === 'picked_up'
  return (
    <>
      <section>
        <h2>The count</h2>
        {all_back && <p><State tone="ok">Everything is back and in good order.</State></p>}
        <Count key={counts.length} order={order} act={act} isOpen={isOpen} />
      </section>
      {damages.length > 0 && (
        <section>
          <h2>Damaged or missing</h2>
          {damages.map((damage) => <Damage key={damage.id} order={order} damage={damage} act={act} isOpen={isOpen} />)}
        </section>
      )}
      {isOpen && counts.length > 0 && openDamages(order).length === 0 && (
        <p className="dialog-buttons"><button type="button" className="button button-blue" disabled={act.isPending} onClick={() => act.mutate({ path: 'close' })}>Close the order, and send the final invoice</button></p>
      )}
    </>
  )
}

type Row = { back: number; damaged: number; note: string }

/** One line per item. The numbers of the crew are already filled in, so the warehouse only corrects them. */
function Count({ order, act, isOpen }: { order: OfficeOrder; act: OrderAct; isOpen: boolean }) {
  const { sent, counts, crew } = order.returns
  const known = new Map(counts.map((count) => [count.item_id, count]))
  const decided = new Set(order.returns.damages.filter((damage) => damage.state !== 'found').map((damage) => damage.item_id))
  const [rows, setRows] = useState<Record<number, Row>>(() => Object.fromEntries(sent.map((item) => {
    const count = known.get(item.item_id) ?? crew[item.code]
    return [item.item_id, { back: Math.min(count?.back ?? item.count, item.count), damaged: count?.damaged ?? 0, note: known.get(item.item_id)?.note ?? '' }]
  })))
  const [isEditing, setEditing] = useState(false)
  const set = (id: number, change: Partial<Row>) => setRows((old) => ({ ...old, [id]: { ...old[id]!, ...change } }))
  const save = (event: FormEvent) => {
    event.preventDefault()
    const changed = sent.filter((item) => !decided.has(item.item_id)).map((item) => ({ item_id: item.item_id, ...rows[item.item_id]! }))
    act.mutate({ path: 'counts', body: { counts: changed } }, { onSuccess: () => setEditing(false) })
  }
  const isForm = isOpen && (isEditing || !counts.length)
  return (
    <form onSubmit={save}>
      <table className="statement count-table">
        <thead><tr><th scope="col">Piece</th><th scope="col">Sent</th><th scope="col">Back</th><th scope="col">Of these damaged</th><th scope="col">Missing</th><th scope="col">Note</th></tr></thead>
        <tbody>
          {sent.map((item) => {
            const row = rows[item.item_id]!
            const missing = item.count - row.back
            const isFixed = !isForm || decided.has(item.item_id)
            const field = (name: 'back' | 'damaged', most: number) => (
              <input type="number" inputMode="numeric" min={0} max={most} value={row[name]} aria-label={`${item.name}, ${name}`} onChange={(event) => set(item.item_id, { [name]: Math.max(0, Math.min(most, Number(event.target.value))) })} />
            )
            return (
              <tr key={item.item_id} className={missing > 0 || row.damaged > 0 ? 'is-short' : ''}>
                <th scope="row">{item.name}</th>
                <td>{item.count}</td>
                <td>{isFixed ? row.back : field('back', item.count)}</td>
                <td>{isFixed ? row.damaged || '' : field('damaged', row.back)}</td>
                <td>{missing || ''}</td>
                <td>{isFixed ? row.note : (missing > 0 || row.damaged > 0) && <input value={row.note} maxLength={300} placeholder="Burn hole, 2 inches" aria-label={`${item.name}, note`} onChange={(event) => set(item.item_id, { note: event.target.value })} />}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      {isOpen && (
        <p className="dialog-buttons">
          {isForm ? <button className="button button-blue" disabled={act.isPending}>Save the count</button> : <button type="button" className="small-button" onClick={() => setEditing(true)}>Correct the count</button>}
          {!counts.length && <button type="button" className="small-button" disabled={act.isPending} onClick={() => act.mutate({ path: 'all-back' })}>{Object.keys(crew).length ? 'As the crew has counted' : 'Everything is back'}</button>}
        </p>
      )}
    </form>
  )
}

const STATES: Record<string, [Tone, string]> = {
  found: ['act', 'Needs a decision'], asked: ['wait', 'The customer has seen it'], answered: ['act', 'The customer has answered'], charged: ['ok', 'On the final invoice'], dropped: ['off', 'Not charged'],
}

function Damage({ order, damage, act, isOpen }: { order: OfficeOrder; damage: DamageFacts; act: OrderAct; isOpen: boolean }) {
  const [amount, setAmount] = useState(damage.amount)
  const [text, setText] = useState(damage.text)
  const [days, setDays] = useState(String(damage.repair_days))
  const problem = act.error && act.variables?.path === `damages/${damage.id}` ? problemOf(act.error) : null
  const [tone, words] = STATES[damage.state] ?? ['off', damage.state]
  const isLost = damage.kind === 'missing'
  const isCovered = !isLost && Boolean(order.options.waiver)
  const decide = (action: 'ask' | 'charge' | 'drop', decision = '') =>
    act.mutate({ path: `damages/${damage.id}`, body: { action, text, repair_days: isLost ? 0 : Number(days) || 0, decision, ...(action !== 'drop' && Number(amount) !== Number(damage.amount) && { amount }), ...(action === 'ask' && { amount }) } })
  const photo = useSend(async (file: File) => {
    const body = new FormData()
    body.set('file', await smallPhoto(file), 'damage.jpg')
    body.set('key', crypto.randomUUID())
    body.set('order_id', String(order.id))
    body.set('damage_id', String(damage.id))
    await request('POST', '/office/returns/photos', body)
  })
  return (
    <article className="damage-card">
      <header><h3>{damage.quantity} × {damage.name}, {isLost ? 'missing' : 'damaged'}</h3><State tone={tone}>{words}</State></header>
      {damage.photo && <a href={`/api/office/files/${damage.photo}`} target="_blank" rel="noreferrer"><img src={`/api/office/files/${damage.photo}`} alt={`Photo: ${damage.text || damage.name}`} /></a>}
      <div>
        {damage.note && <p><b>{damage.agrees ? 'The customer agrees.' : 'The customer sees it differently.'}</b> “{damage.note}”</p>}
        {damage.agrees && !damage.note && <p><b>The customer agrees.</b></p>}
        {problem?.code === 'orders_would_lose' ? <Losing problem={problem} isBusy={act.isPending} onDecide={(decision) => decide((act.variables!.body as { action: 'ask' | 'drop' }).action, decision)} /> : problem && <ProblemNote problem={problem} />}
        {damage.state === 'found' && isOpen ? (
          <>
            {isCovered && <p className="notice">The customer has booked the damage waiver, so this repair is on us.</p>}
            <div className="damage-fields">
              <label className="field"><span>What happened</span><input value={text} maxLength={300} placeholder="Burn hole, 2 inches" onChange={(event) => setText(event.target.value)} /></label>
              {!isCovered && <label className="field"><span>Price in dollars</span><input type="number" min="0" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>}
              {!isLost && <label className="field"><span>Days in repair</span><input type="number" min="0" max="120" value={days} onChange={(event) => setDays(event.target.value)} /></label>}
              <label className="field"><span>{damage.photo ? 'Another photo' : 'Photo'}</span><input type="file" accept="image/*" disabled={photo.isPending} onChange={(event) => { const file = event.target.files?.[0]; if (file) photo.mutate(file) }} /></label>
            </div>
            {photo.error && <ProblemNote problem={problemOf(photo.error)} />}
            <p className="dialog-buttons">
              {!isCovered && <button type="button" className="small-button is-main" disabled={act.isPending} onClick={() => decide('ask')}>Show it to the customer</button>}
              <button type="button" className="small-button" disabled={act.isPending} onClick={() => decide('drop')}>We pay for it</button>
            </p>
          </>
        ) : (
          <>
            <p>{damage.text && `${damage.text}. `}<b>{dollars(damage.amount)}</b>{damage.repair_days > 0 && `, ${damage.repair_days} days in repair`}</p>
            {damage.state === 'asked' && damage.until && <p className="fine">The customer can answer until {dayOf(damage.until)}. After that you can charge it without an answer.</p>}
            {isOpen && WAITING.includes(damage.state) && (
              <p className="dialog-buttons">
                <label className="inline-field">Charge $ <input type="number" min="0.01" step="0.01" max={damage.amount} value={amount} aria-label="Amount to charge" onChange={(event) => setAmount(event.target.value)} /></label>
                <button type="button" className="small-button is-main" disabled={act.isPending} onClick={() => decide('charge')}>Put it on the invoice</button>
                <button type="button" className="small-button" disabled={act.isPending} onClick={() => decide('drop')}>Do not charge it</button>
              </p>
            )}
          </>
        )}
      </div>
    </article>
  )
}
