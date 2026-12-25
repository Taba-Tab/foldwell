/** One message: its words with numbers at every fact, the same numbers beside the fields, and the event that comes out of them. */

import { type ReactNode, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'

import { post, put } from '@/api/client'
import type { FactField, MessageDetail, Segment } from '@/api/office'
import { momentText } from '@/api/orders'
import { Loaded, useRead, useSend } from '@/components/data'
import { Area, Input, read, useForm } from '@/components/Fields'
import { ProblemNote, problemOf } from '@/components/Notice'
import { PlanDrawing, yardOf } from '@/components/PlanDrawing'
import { State } from '@/components/State'
import { TitleBlock } from '@/components/TitleBlock'
import { KIND_NAMES } from '@/plan/parts'

import { messageTone, senderOf } from './Inbox'
import { PageHead } from './Shell'

const NEEDED = ['kind', 'guests', 'date', 'place']
const ARRIVED: Record<string, string> = { website: ', from the website', help: ', from the help page' }
const CHOICES: Record<string, Record<string, string>> = {
  kind: KIND_NAMES,
  ground: { grass: 'Grass', gravel: 'Gravel', asphalt: 'Asphalt', concrete: 'Concrete' },
  cover: { tent: 'Tent', sky: 'Open sky', hall: 'In a hall' },
}

export function Inquiry() {
  const { id } = useParams()
  const [every, setEvery] = useState(30_000)
  const found = useRead<MessageDetail>(`/office/inbox/${id}`, { every })
  const isWaiting = found.data?.draft_state === 'waiting'
  // A new message is read in the background. This takes a moment, so the page looks again every second.
  useEffect(() => setEvery(isWaiting ? 1_000 : 30_000), [isWaiting])
  return <Loaded from={found}>{(message) => <Page key={message.id} message={message} />}</Loaded>
}

function Page({ message }: { message: MessageDetail }) {
  const path = `/office/inbox/${message.id}`
  const { draft } = message
  const isOpen = message.state === 'new'
  const act = useSend((action: string) => post(`${path}/${action}`))
  const marks = calloutsOf(message)
  const reply = <Reply message={message} />
  return (
    <>
      <PageHead title={message.title} lead={<><State tone={messageTone(message)}>{message.state_words}</State><Link to="/office/inbox">All messages</Link></>}>
        {isOpen && <button type="button" className="small-button" disabled={act.isPending} onClick={() => act.mutate('close')}>Close without an answer</button>}
        {message.state === 'closed' && <button type="button" className="small-button" disabled={act.isPending} onClick={() => act.mutate('open')}>Open again</button>}
      </PageHead>
      {act.error && <ProblemNote problem={problemOf(act.error)} />}
      {message.notices.map((notice) => <p key={notice} className="notice notice-act">{notice}</p>)}
      <div className={`inquiry${isOpen ? '' : ' is-over'}`}>
        <article className="letter" aria-label="The message">
          <dl>
            <div><dt>From</dt><dd>{senderOf(message)}</dd></div>
            {message.email && message.name && <div><dt>Email</dt><dd>{message.email}</dd></div>}
            {message.phone && (message.name || message.email) && <div><dt>Phone</dt><dd>{message.phone}</dd></div>}
            <div><dt>Arrived</dt><dd>{momentText(message.received_at)}{ARRIVED[message.source] ?? ''}</dd></div>
            {message.subject.length > 0 && <div><dt>Subject</dt><dd lang={message.language}><Marked parts={message.subject} marks={marks} /></dd></div>}
          </dl>
          <div className="letter-body" lang={message.language}><Marked parts={message.body} marks={marks} /></div>
        </article>
        {!isOpen && <Answer message={message} />}
        <section className="inquiry-facts" aria-label="What the message says">
          <header>
            <h2>What it says</h2>
            {draft && <p className="fine">{draft.label}{isOpen && <> <button type="button" className="text-button" disabled={act.isPending} onClick={() => act.mutate('read')}>Read again</button></>}</p>}
          </header>
          {message.draft_state === 'waiting' && <p className="app-wait" role="status">The message is being read.</p>}
          {message.draft_state === 'failed' && !draft && <p className="notice">The message could not be read. Please fill in the fields by hand, or <button type="button" className="text-button" onClick={() => act.mutate('read')}>read it again</button>.</p>}
          <div className="facts">
            {message.fields.map((field) => <Fact key={`${field.name}${field.value}`} field={field} callout={marks[field.name]?.sign} path={path} isOpen={isOpen && message.draft_state !== 'waiting'} />)}
          </div>
          {draft && <Wishes draft={draft} marks={marks} leftOut={message.event?.left_out ?? []} />}
        </section>
        {isOpen && isAsking(message) && reply}
        {isOpen && (
          <section className="inquiry-event" aria-label="The event as a drawing">
            {message.event ? <Drawn message={message} event={message.event} /> : <p className="empty">{message.no_event}</p>}
          </section>
        )}
        {isOpen && !isAsking(message) && reply}
      </div>
    </>
  )
}

/** Without these facts there is no quote, so the questions to the customer come first. */
const isAsking = (message: MessageDetail) => message.fields.some((field) => NEEDED.includes(field.name) && field.value === null)

// ---------------------------------------------------------------- the marked words

interface Callout { sign: string; name: string; kind: string }

/** Facts get numbers in the order of the fields, wishes get letters. The message and the fields show the same signs. */
function calloutsOf({ fields, draft, subject, body }: MessageDetail): Record<string, Callout> {
  const used = new Set([...subject, ...body].map((part) => part.mark))
  const facts = fields.filter((field) => used.has(field.name)).map((field) => [field.name, field.label, 'fact'] as const)
  const wishes = (draft?.wishes ?? []).map((wish, index) => [`wish-${index}`, wish.wanted ? wish.name : `No ${wish.name}`, 'wish'] as const)
  const unknown = (draft?.unknown ?? []).map((_, index) => [`unknown-${index}`, 'Not in our catalog', 'unknown'] as const)
  const letters = [...wishes, ...unknown].filter(([mark]) => used.has(mark))
  return Object.fromEntries([
    ...facts.map(([mark, name, kind], index) => [mark, { sign: String(index + 1), name, kind }]),
    ...letters.map(([mark, name, kind], index) => [mark, { sign: String.fromCharCode(97 + index), name, kind }]),
  ])
}

const Sign = ({ callout, children }: { callout: Callout | undefined; children?: ReactNode }) => (callout ? <span className={`callout is-${callout.kind}`} aria-hidden="true">{callout.sign}</span> : <>{children}</>)

function Marked({ parts, marks }: { parts: Segment[]; marks: Record<string, Callout> }) {
  return parts.map(({ text, mark }, index) => {
    const callout = marks[mark]
    if (!callout) return text
    // The sign stays on the line of the last word.
    const last = text.search(/\S+$/)
    return <mark key={index} className={`is-${callout.kind}`}>{text.slice(0, last)}<span className="tail">{text.slice(last)}<Sign callout={callout} /></span><span className="hidden"> ({callout.name})</span></mark>
  })
}

// ---------------------------------------------------------------- the fields

function Fact({ field, callout, path, isOpen }: { field: FactField; callout: string | undefined; path: string; isOpen: boolean }) {
  const [wrong, setWrong] = useState('')
  const saving = useSend((value: string) => put(`${path}/facts/${field.name}`, { value: value || null }))
  const save = (value: string) => {
    setWrong('')
    if (value !== String(field.value ?? '')) saving.mutate(value, { onError: (error) => setWrong(problemOf(error).message) })
  }
  const isMissing = field.value === null
  const id = `fact-${field.name}`
  const notes = [
    field.words && isMissing && `It says “${field.words}”.`, field.note, field.origin === 'person' && (field.read ? `The message was read as “${field.read}”. A person has corrected it.` : 'Filled in by a person.'),
    field.origin === 'planner' && 'From the planner on the website.',
  ].filter(Boolean)
  return (
    <div className={`fact${isMissing ? ' is-missing' : ''}`}>
      <span className="fact-sign">{callout && <span className="callout is-fact" aria-hidden="true">{callout}</span>}</span>
      <label htmlFor={isOpen ? (field.name === 'time' ? `${id}-0` : id) : undefined}>{field.label}</label>
      <div className="fact-value">
        {isOpen ? <Control id={id} field={field} save={save} isWrong={Boolean(wrong)} /> : <p>{field.text || 'Not said'}</p>}
        {isOpen && isMissing && NEEDED.includes(field.name) && !wrong && <State tone="wait">Missing</State>}
        {field.name === 'place' && field.text !== String(field.value ?? '') && <span className="fact-more">{field.text.split(',')[0]}</span>}
      </div>
      {(notes.length > 0 || wrong) && <p className={wrong ? 'field-problem' : 'fact-note'} id={`${id}-note`}>{wrong || notes.join(' ')}</p>}
    </div>
  )
}

/** Saves when the field is left, and lists save at once. */
function Control({ id, field, save, isWrong }: { id: string; field: FactField; save: (value: string) => void; isWrong: boolean }) {
  const value = String(field.value ?? '')
  const common = { id, defaultValue: value, 'aria-invalid': isWrong || undefined, 'aria-describedby': `${id}-note` }
  const typed = { onBlur: (event: { target: { value: string } }) => save(event.target.value.trim()), onKeyDown: (event: { key: string; currentTarget: HTMLElement }) => { if (event.key === 'Enter') event.currentTarget.blur() } }
  const choices = CHOICES[field.name]
  if (choices) {
    return (
      <select {...common} onChange={(event) => save(event.target.value)}>
        <option value="">Not said</option>
        {Object.entries(choices).map(([code, name]) => <option key={code} value={code}>{name}</option>)}
      </select>
    )
  }
  if (field.name === 'time') return <Times id={id} value={value} save={save} />
  if (field.name === 'date') return <input type="date" {...common} {...typed} />
  if (field.name === 'place') return <input {...common} {...typed} maxLength={60} autoComplete="off" placeholder="ZIP or town" />
  return <input type="number" inputMode="numeric" min="1" step="1" {...common} {...typed} placeholder={field.name === 'budget' ? 'Dollars' : undefined} />
}

function Times({ id, value, save }: { id: string; value: string; save: (value: string) => void }) {
  const [times, setTimes] = useState(() => [value.split('-')[0] ?? '', value.split('-')[1]?.replace('24:', '00:') ?? ''])
  const done = () => save(times[0] ? times.filter(Boolean).join('-') : '')
  return (
    <span className="times" onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) done() }}>
      {['Start', 'End'].map((name, index) => (
        <input key={name} id={`${id}-${index}`} type="time" aria-label={index ? `Time, ${name.toLowerCase()}` : undefined} value={times[index]} onChange={(event) => setTimes(times.map((time, other) => (other === index ? event.target.value : time)))} />
      ))}
    </span>
  )
}

// ---------------------------------------------------------------- wishes

function Wishes({ draft, marks, leftOut }: { draft: NonNullable<MessageDetail['draft']>; marks: Record<string, Callout>; leftOut: string[] }) {
  return (
    <>
      {draft.wishes.length > 0 && (
        <section className="wishes" aria-label="Wishes from our catalog">
          <h3>Wishes</h3>
          <ul>
            {draft.wishes.map((wish, index) => (
              <li key={`${wish.code}${index}`}>
                <Sign callout={marks[`wish-${index}`]}><span className="callout is-wish" aria-hidden="true">·</span></Sign>
                <span>{wish.wanted ? '' : 'No '}{wish.quantity > 0 && `${wish.quantity} × `}{wish.name}{wish.wanted && leftOut.includes(wish.name) && <small>No free place on the drawing</small>}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {draft.unknown.length > 0 && (
        <section className="wishes" aria-label="Not in our catalog">
          <h3>Not in our catalog</h3>
          <ul>{draft.unknown.map((words, index) => <li key={words}><Sign callout={marks[`unknown-${index}`]}><span className="callout is-unknown" aria-hidden="true">·</span></Sign><span>{words}</span></li>)}</ul>
        </section>
      )}
      {draft.thrown.length > 0 && (
        <section className="wishes" aria-label="Thrown away">
          <h3>Thrown away</h3>
          <ul>{draft.thrown.map((thrown) => <li key={`${thrown.name}${thrown.words}`}><span className="callout is-off" aria-hidden="true">×</span><span>{thrown.label}: {thrown.value}<small>{thrown.reason}{thrown.words && ` “${thrown.words}”`}</small></span></li>)}</ul>
        </section>
      )}
    </>
  )
}

// ---------------------------------------------------------------- the drawing and the answer

const USUAL: Record<string, string> = {
  date: 'Nobody has named the day. The price is the one of a usual Saturday.',
  place: 'Without a ZIP code of our area, the price has no delivery in it.',
}

function Drawn({ message, event: { look, usual, budget_words } }: { message: MessageDetail; event: NonNullable<MessageDetail['event']> }) {
  const { document, availability } = look
  const hasDay = !usual.includes('date')
  const state = !hasDay ? { tone: 'wait' as const, text: 'No day yet' } : availability.free ? { tone: 'ok' as const, text: 'Free that day' } : { tone: 'act' as const, text: 'Not free that day' }
  return (
    <>
      <PlanDrawing pieces={document.pieces} models={document.models} yard={yardOf(document)} label={look.words} />
      <TitleBlock
        name="Drawn from the message" title={look.title} scale={look.scale} date={document.answers.event_date} dateText={hasDay ? undefined : 'Not said'} guests={document.answers.guests} tent={look.tent}
        total={look.price.total} totalName={look.price.delivery_known ? 'Everything, with tax' : 'With tax, no delivery'} second={{ name: 'Deposit', amount: look.price.deposit }} state={state}
      >
        <Link className={`button button-block ${usual.length ? 'button-second' : 'button-blue'}`} to={`/office/inbox/${message.id}/quote`}>Make the quote</Link>
      </TitleBlock>
      {budget_words && <p className="fine">{budget_words}</p>}
      {usual.map((name) => <p key={name} className="fine">{USUAL[name]}</p>)}
      {hasDay && !availability.free && <p className="fine">{availability.message}</p>}
    </>
  )
}

/** The prepared text belongs to the person who reads it. A new draft never replaces words that somebody has typed. */
function Reply({ message }: { message: MessageDetail }) {
  const prepared = message.draft?.reply ?? ''
  const [typed, setTyped] = useState<string | null>(null)
  const sending = useSend((body: unknown) => post(`/office/inbox/${message.id}/reply`, body))
  const { form, errors, problem, isBusy } = useForm(async (values) => {
    await sending.mutateAsync({ text: read(values, 'text'), name: read(values, 'name'), email: read(values, 'email') })
  })
  const isMissing = isAsking(message)
  const questions = message.draft?.questions ?? []
  return (
    <section className="reply">
      <h2>{isMissing ? 'Ask for what is missing' : 'Or answer without a quote'}</h2>
      {questions.length > 0 && <p className="fine">The customer asks {questions.map((words) => `“${words}”`).join(' ')} The prepared text does not answer this yet.</p>}
      <form className="form" {...form}>
        {problem && <ProblemNote problem={problem} />}
        {!message.email && (
          <div className="two-fields">
            <Input label="Name" name="name" errors={errors} defaultValue={message.name} required maxLength={120} />
            <Input label="Email" name="email" type="email" errors={errors} required maxLength={200} help={message.phone ? `Not in the message. Ask by phone: ${message.phone}` : 'Not in the message'} />
          </div>
        )}
        <Area label={<span className="hidden">Your reply</span>} name="text" errors={errors} lang={message.language} required minLength={10} maxLength={6000} rows={Math.min(14, Math.max(6, prepared.length / 62 + prepared.split('\n').length))} value={typed ?? prepared} onChange={(event) => setTyped(event.target.value)} />
        <div className="dialog-buttons">
          <button className={`button${isMissing ? ' button-blue' : ' button-second'}`} disabled={isBusy}>{isBusy ? 'Sending' : isMissing ? 'Send the questions' : 'Send only the reply'}</button>
          {typed !== null && typed !== prepared && <button type="button" className="text-button" onClick={() => setTyped(null)}>Take the prepared text again</button>}
          <p className="fine">Greeting and address are added when it is sent{message.language === 'es' && ', also in Spanish'}.</p>
        </div>
      </form>
    </section>
  )
}

function Answer({ message }: { message: MessageDetail }) {
  const who = message.answered_by || 'Somebody'
  const when = message.answered_at ? momentText(message.answered_at) : ''
  if (message.state === 'closed') return <section className="reply"><p className="answer-line">{who} closed this message on {when} without an answer.</p></section>
  return (
    <section className="reply">
      <h2>The answer</h2>
      <p className="answer-line">{who}, {when}{message.order && <>, with the quote <Link to={`/office/orders/${message.order.id}`}>{message.order.number}, {message.order.title}</Link></>}</p>
      {message.answer && <blockquote lang={message.language}>{message.answer}</blockquote>}
    </section>
  )
}
