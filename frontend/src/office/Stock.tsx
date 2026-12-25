/** Items and days: what is free, tight and full at a glance. One click shows who uses an item. */

import { type CSSProperties, type FormEvent, type KeyboardEvent, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { ApiError, post } from '@/api/client'
import { type Level, type StockChange, type StockDay, type Timeline, addDays, plainDay, shortDay } from '@/api/office'
import { dayText, longDay, monthDay } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { useMedia } from '@/components/hooks'
import { ProblemNote, problemOf } from '@/components/Notice'

import { PageHead } from './Shell'
import { Losing } from './order'

const LEVELS: Record<Level, string> = { free: 'free', tight: 'nearly gone', full: 'nothing left', short: 'too few' }

export function Stock() {
  const [asked, setAsked] = useSearchParams()
  const isNarrow = useMedia('(max-width: 900px)')
  const days = isNarrow ? 7 : 21
  const [first, group, text, busy] = ['first', 'group', 'text', 'busy'].map((name) => asked.get(name) ?? '') as [string, string, string, string]
  const [item, day] = [asked.get('item'), asked.get('day')]
  // A link from the list of today brings an item and a day, so the timeline opens around this day.
  const from = first || (day ? addDays(day, -3) : '')
  const query = new URLSearchParams({ days: String(days), ...(from && { first: from }), ...(group && { group }), ...(text && { text }) })
  const found = useRead<Timeline>(`/office/stock?${query}`, { keeps: true })
  function ask(changes: Record<string, string>): void {
    const next = new URLSearchParams(asked)
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    setAsked(next, { replace: true })
  }
  return (
    <>
      <PageHead title="Stock" lead="The number is what is still free on that day, after cleaning and repair." />
      <div className="filters">
        <label className="grow">Item <input type="search" value={text} placeholder="Chair, tent, heater" onChange={(event) => ask({ text: event.target.value })} /></label>
        <label>Group <select value={group} onChange={(event) => ask({ group: event.target.value })}><option value="">All groups</option>{found.data?.groups.map((one) => <option key={one.slug} value={one.slug}>{one.name}</option>)}</select></label>
        <label className="inline-check"><input type="checkbox" checked={busy === '1'} onChange={(event) => ask({ busy: event.target.checked ? '1' : '' })} /> Only what gets tight</label>
        <div className="stepper">
          <button type="button" className="small-button" onClick={() => ask({ first: addDays(found.data?.first ?? from, -days), day: '', item: '' })}>Earlier</button>
          <button type="button" className="small-button" onClick={() => ask({ first: '', day: '', item: '' })}>Today</button>
          <button type="button" className="small-button" onClick={() => ask({ first: addDays(found.data?.first ?? from, days), day: '', item: '' })}>Later</button>
        </div>
      </div>
      <Loaded from={found}>
        {(timeline) => <Table timeline={timeline} onlyBusy={busy === '1'} onOpen={(code, date) => ask({ item: code, day: date, first: timeline.first })} />}
      </Loaded>
      {item && day && <DayWindow key={item + day} code={item} day={day} onDay={(next) => ask({ day: next })} onClose={() => ask({ item: '', day: '', first: found.data?.first ?? '' })} />}
    </>
  )
}

function Table({ timeline, onlyBusy, onOpen }: { timeline: Timeline; onlyBusy: boolean; onOpen: (code: string, day: string) => void }) {
  const items = useMemo(() => timeline.items.filter((item) => !onlyBusy || item.cells.some((cell) => cell.level !== 'free')), [timeline, onlyBusy])
  const months = useMemo(() => {
    const names = timeline.days.map((day) => plainDay(day).replace(/ \d+, /, ' '))
    return [...new Set(names)].map((name) => ({ name, span: names.filter((one) => one === name).length }))
  }, [timeline])
  /** The arrow keys walk through the table, so Tab needs only one stop for all of it. */
  function walk(event: KeyboardEvent<HTMLTableElement>): void {
    const step = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] }[event.key]
    const cell = (event.target as HTMLElement).closest<HTMLButtonElement>('button[data-row]')
    if (!step || !cell) return
    event.preventDefault()
    const goal = event.currentTarget.querySelector<HTMLButtonElement>(`button[data-row="${Number(cell.dataset.row) + step[0]!}"][data-column="${Number(cell.dataset.column) + step[1]!}"]`)
    goal?.focus()
  }
  if (!items.length) return <p className="empty">{onlyBusy ? 'Nothing gets tight in these days.' : 'No item has this name.'}</p>
  let group = ''
  return (
    <>
      <div className="stock-scroll">
        <table className="stock-table" onKeyDown={walk}>
          <thead>
            <tr><td />{months.map((month) => <th key={month.name} colSpan={month.span} scope="colgroup">{month.name}</th>)}</tr>
            <tr><th scope="col">Item</th>{timeline.days.map((day) => <th key={day} scope="col" className={dayClass(day, timeline.today)}><span>{shortDay(day).split(' ')[0]!.slice(0, 2)}</span>{day.slice(8).replace(/^0/, '')}</th>)}</tr>
          </thead>
          {/* One line above the first item of each group */}
          <tbody>
            {items.map((item, row) => {
              const isNew = item.group !== group
              group = item.group
              return [
                isNew && <tr key={item.group} className="stock-group"><th scope="rowgroup" colSpan={timeline.days.length + 1}>{item.group}</th></tr>,
                <tr key={item.code}>
                  <th scope="row">{item.name}<span className="numbers">{item.owned}</span></th>
                  {item.cells.map((cell, column) => {
                    const day = timeline.days[column]!
                    return (
                      <td key={day} className={`is-${cell.level} ${dayClass(day, timeline.today)}`}>
                        <button type="button" style={shade(cell)} data-row={row} data-column={column} tabIndex={row === 0 && column === 0 ? 0 : -1} aria-label={`${item.name}, ${dayText(day)}: ${cell.free} of ${cell.usable} free, ${LEVELS[cell.level]}`} onClick={() => onOpen(item.code, day)}>{cell.free < 0 ? `−${-cell.free}` : cell.free}</button>
                      </td>
                    )
                  })}
                </tr>,
              ]
            })}
          </tbody>
        </table>
      </div>
      <ul className="stock-legend" aria-label="What the marks mean">
        <li className="is-free"><i>84</i> free, and the darker the blue, the more is out</li>
        <li className="is-tight"><i>1</i> the last one, or a fifth and less</li>
        <li className="is-full"><i>0</i> nothing left</li>
        <li className="is-short"><i>−3</i> more needed than there is</li>
      </ul>
    </>
  )
}

/** How much of an item is out, for the blue behind the number */
const shade = ({ used, usable }: Timeline['items'][number]['cells'][number]) => (used > 0 && usable > 0 ? { '--used': (used / usable).toFixed(2) } as CSSProperties : undefined)

const dayClass = (day: string, today: string) => {
  const weekday = new Date(`${day}T00:00:00Z`).getUTCDay()
  return [day === today && 'is-today', (weekday === 0 || weekday === 6) && 'is-weekend', weekday === 1 && 'is-monday'].filter(Boolean).join(' ')
}

// -------------------------------------------------------------- behind one cell

type Form = '' | 'owned' | 'repair' | 'partner'

function DayWindow({ code, day, onDay, onClose }: { code: string; day: string; onDay: (day: string) => void; onClose: () => void }) {
  const found = useRead<StockDay>(`/office/stock/${code}/${day}`)
  return (
    <Dialog title={found.data ? `${found.data.name}, ${dayText(day)}` : 'One moment'} className="dialog-wide" onClose={onClose}>
      <Loaded from={found}>{(facts) => <Day facts={facts} onDay={onDay} />}</Loaded>
    </Dialog>
  )
}

function Day({ facts, onDay }: { facts: StockDay; onDay: (day: string) => void }) {
  const [form, setForm] = useState<Form>('')
  const [said, setSaid] = useState('')
  const usable = facts.owned + facts.partner - facts.repair
  const rows: [string, number][] = [['We own', facts.owned], ['Rented from a partner', facts.partner], ['In repair', -facts.repair], ['Booked', -facts.booked], ['Held', -facts.held]]
  const done = (message: string) => { setForm(''); setSaid(message) }
  return (
    <div className="stock-day">
      <div>
        <table className="statement stock-sum">
          <tbody>{rows.filter(([name, count]) => count || name === 'We own').map(([name, count]) => <tr key={name}><th scope="row">{name}</th><td>{count < 0 ? `−${-count}` : count}</td></tr>)}</tbody>
          <tfoot><tr><th scope="row">{facts.missing ? 'Missing' : 'Free'}</th><td>{facts.missing || facts.free}</td></tr></tfoot>
        </table>
        <p className="fine">{usable} can go out on this day. After the pickup, {facts.cleaning_days === 1 ? 'one day' : `${facts.cleaning_days} days`} of cleaning.</p>
        <p className="dialog-buttons"><button type="button" className="text-button" onClick={() => onDay(addDays(facts.day, -1))}>Day before</button><button type="button" className="text-button" onClick={() => onDay(addDays(facts.day, 1))}>Next day</button></p>
      </div>
      <div>
        <h3>Who has them</h3>
        {facts.orders.length === 0 ? <p>Nobody.</p> : (
          <ul className="paper-list">{facts.orders.map((order) => <li key={order.id}><Link to={`/office/orders/${order.id}`}>F-{order.number} {order.title}</Link><span>{order.pieces} pieces, event on {monthDay(order.event_date)}</span></li>)}</ul>
        )}
        <h3>Change the number</h3>
        {said && <p className="notice notice-ok" role="status">{said}</p>}
        <div className="switch" role="group" aria-label="What has changed?">
          {([['repair', 'Send to repair'], ['partner', 'Rent from a partner'], ['owned', 'Bought or lost']] as const).map(([name, title]) => <button key={name} type="button" aria-pressed={form === name} onClick={() => { setForm(form === name ? '' : name); setSaid('') }}>{title}</button>)}
        </div>
        {form && <ChangeForm key={form} facts={facts} kind={form} onDone={done} />}
        <Changes facts={facts} onDone={done} />
      </div>
    </div>
  )
}

/** A change is sent once without a decision. If orders would lose something, the server lists them, and the office decides. */
export function ChangeForm({ facts, kind, onDone }: { facts: Pick<StockDay, 'code' | 'owned' | 'day'>; kind: Exclude<Form, ''>; onDone: (message: string) => void }) {
  const path = `/office/stock/${facts.code}/${kind === 'owned' ? 'owned' : 'changes'}`
  const saving = useSend((body: object) => post<{ message: string }>(path, body), (answer) => onDone(answer.message))
  const [sent, setSent] = useState<object>({})
  const problem = saving.error ? problemOf(saving.error) : null
  function send(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const text = (name: string) => String(values.get(name) ?? '').trim()
    const body = kind === 'owned' ? { owned: Number(text('count')), reason: text('reason') } : { kind, quantity: Number(text('count')), first: text('first'), last: text('last'), reason: text('reason') }
    setSent(body)
    saving.mutate(body)
  }
  return (
    <form className="stock-form" onSubmit={send}>
      {problem?.code === 'orders_would_lose'
        ? <Losing problem={problem} isBusy={saving.isPending} onDecide={(decision) => saving.mutate({ ...sent, decision })} />
        : problem && <ProblemNote problem={problem} />}
      <label className="field"><span>{kind === 'owned' ? 'We own from now on' : 'Pieces'}</span><input name="count" type="number" min={kind === 'owned' ? 0 : 1} max="5000" required defaultValue={kind === 'owned' ? facts.owned : 1} /></label>
      {kind !== 'owned' && <><label className="field"><span>From</span><input name="first" type="date" required defaultValue={facts.day} /></label><label className="field"><span>Until</span><input name="last" type="date" required defaultValue={addDays(facts.day, kind === 'repair' ? 6 : 0)} /></label></>}
      <label className="field is-wide"><span>Why?</span><input name="reason" required minLength={3} maxLength={300} placeholder={{ owned: 'Bought 40 more', repair: 'Torn seam', partner: 'Rented for the gala' }[kind]} /></label>
      <button className="small-button is-main" disabled={saving.isPending}>{saving.isPending ? 'Saving' : 'Save'}</button>
    </form>
  )
}

const KINDS: Record<StockChange['kind'], (count: number) => string> = {
  owned: (count) => (count < 0 ? `${-count} fewer` : `${count} more`), repair: (count) => `${count} in repair`, partner: (count) => `${count} from a partner`,
}

function Changes({ facts, onDone }: { facts: StockDay; onDone: (message: string) => void }) {
  const ending = useSend((change: StockChange) => post<{ message: string }>(`/office/stock/changes/${change.id}/end`).catch((error: unknown) => {
    // Pieces of a partner that orders still need: they stay until somebody has decided about these orders.
    if (error instanceof ApiError && error.problem.code === 'orders_would_lose') throw new Error(error.problem.message)
    throw error
  }), (answer) => onDone(answer.message))
  if (!facts.changes.length) return null
  return (
    <>
      <h3>What has changed before</h3>
      {ending.error && <p className="notice notice-act" role="alert">{ending.error.message}</p>}
      <ul className="paper-list">
        {facts.changes.map((change) => (
          <li key={change.id}>
            <span><b>{KINDS[change.kind](change.quantity)}</b>{change.first && change.last && <>, {monthDay(change.first)} to {longDay(change.last)}</>}. {change.reason}{change.by && ` (${change.by})`}</span>
            {change.is_open && <button type="button" className="text-button" disabled={ending.isPending} onClick={() => ending.mutate(change)}>{change.kind === 'repair' ? 'Repaired earlier' : 'Back earlier'}</button>}
          </li>
        ))}
      </ul>
    </>
  )
}
