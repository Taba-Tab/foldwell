/** One sentence with four gaps: "A garden wedding for 120 people on June 12 in 92024." */

import { type FormEvent, useEffect, useState } from 'react'

import { type Answers, longDay, monthDay } from '@/api/plans'
import { KIND_NAMES } from '@/plan/parts'

export const LEAST = 10
export const MOST = 300
/** The office draws messages before somebody has said where the event is. The same value stands in backend/app/services/drafts.py. */
export const NO_ZIP = '00000'
const draftOf = (answers: Answers) => ({ guests: String(answers.guests), zip: answers.zip === NO_ZIP ? '' : answers.zip, event_date: answers.event_date })

export function Sentence({ answers, onAnswer }: { answers: Answers; onAnswer: (changes: Partial<Answers>) => void }) {
  const [draft, setDraft] = useState(() => draftOf(answers))
  useEffect(() => setDraft(draftOf(answers)), [answers])
  const guests = Number(draft.guests)
  const tooMany = guests > MOST

  function send(event?: FormEvent): void {
    event?.preventDefault()
    const changes: Partial<Answers> = {}
    if (guests !== answers.guests && guests >= LEAST && !tooMany) changes.guests = guests
    if (draft.zip !== answers.zip && /^\d{5}$/.test(draft.zip)) changes.zip = draft.zip
    if (draft.event_date !== answers.event_date && draft.event_date) Object.assign(changes, { event_date: draft.event_date, delivery_day: null, pickup_day: null })
    if (Object.keys(changes).length) onAnswer(changes)
  }

  return (
    <form className="sentence plan-sentence" onSubmit={send}>
      <h1 className="hidden">{KIND_NAMES[answers.kind]} for {answers.guests} on {longDay(answers.event_date)}</h1>
      <p>
        A <label><span className="hidden">Kind of event</span>
          <select value={answers.kind} onChange={(event) => onAnswer({ kind: event.target.value })}>{Object.entries(KIND_NAMES).map(([code, name]) => <option key={code} value={code}>{name.toLowerCase()}</option>)}</select>
        </label>{' '}
        for <label><span className="hidden">Number of guests</span>
          <input name="guests" type="number" inputMode="numeric" min={LEAST} value={draft.guests} aria-invalid={tooMany || guests < LEAST} aria-describedby={tooMany ? 'too-many' : undefined} onChange={(event) => setDraft({ ...draft, guests: event.target.value })} onBlur={() => send()} />
        </label> people{' '}
        <span className="together">on <label className="day-field"><span className="hidden">Date of the event</span>
          <span className="day-text" aria-hidden="true">{draft.event_date ? monthDay(draft.event_date) : 'which day'}</span>
          <input name="date" type="date" value={draft.event_date} onChange={(event) => { setDraft({ ...draft, event_date: event.target.value }) }} onBlur={() => send()} onClick={(event) => event.currentTarget.showPicker?.()} />
        </label></span>{' '}
        <span className="together">in <label><span className="hidden">ZIP code of the event</span>
          <input name="zip" inputMode="numeric" pattern="[0-9]{5}" maxLength={5} placeholder="ZIP" value={draft.zip} onChange={(event) => setDraft({ ...draft, zip: event.target.value })} onBlur={() => send()} />
        </label>.</span>
        <button className="hidden">Draw it</button>
      </p>
      {tooMany && (
        <p id="too-many" className="notice" role="alert">
          For more than {MOST} guests, a person plans with you. <a href={`/contact?${new URLSearchParams({ large: '1', kind: answers.kind, guests: draft.guests, date: draft.event_date, zip: draft.zip })}`}>Send us these answers</a>, and we will call you.
        </p>
      )}
      {draft.guests !== '' && guests < LEAST && <p className="notice" role="alert">We plan from {LEAST} guests on.</p>}
    </form>
  )
}
