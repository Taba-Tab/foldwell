/** Two lists for hands with gloves: ticking packs while loading, and counting what comes back. */

import { useState } from 'react'

import { type CountedBack, type CrewItem, type CrewStop, numbersOf } from './line'
import { phone, usePhone } from './phone'

const Tick = () => <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12.5 10 18 20 6.5" /></svg>

/** 120 chairs are 12 taps, one for each stack of 10. */
export function LoadList({ stop }: { stop: CrewStop }) {
  const { line } = usePhone()
  const done = numbersOf(stop, line, 'check')
  const packs = (item: CrewItem) => Math.min(done[item.code] ?? 0, item.packs.length)
  const ready = stop.items.filter((item) => packs(item) === item.packs.length).length
  const set = (item: CrewItem, value: number) => phone.report(stop, 'check', { checked: { [item.code]: value } })
  return (
    <>
      <div className="list-head">
        <p role="status"><b>{ready} of {stop.items.length}</b> lines are on the truck</p>
        {ready < stop.items.length && <button type="button" className="text-button" onClick={() => phone.report(stop, 'check', { checked: Object.fromEntries(stop.items.map((item) => [item.code, item.packs.length])) })}>Tick all</button>}
      </div>
      <ul className="load-list">
        {stop.items.map((item) => {
          const [now, all] = [packs(item), item.packs.length]
          const isDone = now === all
          // "12 of 12 stacks of 10", but "1 bag of 10 and 5 more"
          const areEven = all > 1 && item.packs.at(-1) === item.packs[0]
          return (
            <li key={item.code} className={isDone ? 'is-done' : ''}>
              <button type="button" className="load-row" disabled={isDone} onClick={() => set(item, now + 1)} aria-label={`${item.count} ${item.name}, ${now} of ${all} loaded. ${isDone ? 'Complete' : `Add ${item.packs[now]}`}`}>
                <span className="load-count">{item.count}</span>
                <span className="load-name"><b>{item.name}</b>{item.words && <small>{areEven ? `${now} of ${item.words}` : item.words}</small>}</span>
                <span className="load-tick">{isDone ? <Tick /> : all > 1 ? `+${item.packs[now]}` : ''}</span>
                {all > 1 && <span className="load-packs" aria-hidden="true">{all <= 40 ? item.packs.map((_, i) => <i key={i} className={i < now ? 'is-on' : ''} />) : <i className="is-on" style={{ flexGrow: now }} />}{all > 40 && <i style={{ flexGrow: all - now }} />}</span>}
              </button>
              {now > 0 && <button type="button" className="load-less" onClick={() => set(item, now - 1)} aria-label={`${item.name}: take ${item.packs[now - 1]} off again`}>−</button>}
            </li>
          )
        })}
      </ul>
    </>
  )
}

/** At the pickup: most lines are complete, so that is one tap. Only the others need numbers. */
export function CountList({ stop, isOpen }: { stop: CrewStop; isOpen: boolean }) {
  const { line } = usePhone()
  const counted = numbersOf(stop, line, 'count')
  const [editing, setEditing] = useState('')
  const ready = stop.items.filter((item) => counted[item.code]).length
  const set = (code: string, value: CountedBack) => phone.report(stop, 'count', { counted: { [code]: value } })
  const rest = stop.items.filter((item) => !counted[item.code])
  return (
    <>
      <div className="list-head">
        <p role="status"><b>{ready} of {stop.items.length}</b> lines are counted</p>
        {isOpen && rest.length > 0 && <button type="button" className="text-button" onClick={() => phone.report(stop, 'count', { counted: Object.fromEntries(rest.map((item) => [item.code, { back: item.count, damaged: 0 }])) })}>{ready ? 'The rest is all right' : 'All back, nothing broken'}</button>}
      </div>
      <ul className="load-list count-list">
        {stop.items.map((item) => {
          const now = counted[item.code]
          const [missing, damaged] = [now ? item.count - now.back : 0, now?.damaged ?? 0]
          const isEditing = editing === item.code
          const change = (nextMissing: number, nextDamaged: number) => {
            const lost = Math.min(item.count, Math.max(0, nextMissing))
            set(item.code, { back: item.count - lost, damaged: Math.min(item.count - lost, Math.max(0, nextDamaged)) })
          }
          return (
            <li key={item.code} className={now ? (missing || damaged ? 'is-short' : 'is-done') : ''}>
              <div className="count-row">
                <span className="load-count">{item.count}</span>
                <span className="load-name"><b>{item.name}</b>{now && <small>{missing || damaged ? [missing && `${missing} missing`, damaged && `${damaged} damaged`].filter(Boolean).join(', ') : 'All back'}</small>}</span>
                {isOpen && (
                  <>
                    <button type="button" className="crew-button" aria-expanded={isEditing} onClick={() => { setEditing(isEditing ? '' : item.code); if (!now) change(0, 0) }}>{isEditing ? 'Done' : 'Not all'}</button>
                    <button type="button" className="count-all" aria-pressed={Boolean(now) && !missing && !damaged} aria-label={`${item.name}: all back`} onClick={() => { change(0, 0); setEditing('') }}><Tick /></button>
                  </>
                )}
              </div>
              {isEditing && (
                <div className="count-fields">
                  <Counter name="Missing" value={missing} most={item.count} onChange={(value) => change(value, damaged)} />
                  <Counter name="Damaged" value={damaged} most={item.count - missing} onChange={(value) => change(missing, value)} />
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </>
  )
}

function Counter({ name, value, most, onChange }: { name: string; value: number; most: number; onChange: (value: number) => void }) {
  return (
    <div className="counter" role="group" aria-label={name}>
      <span>{name}</span>
      <button type="button" onClick={() => onChange(value - 1)} disabled={value <= 0} aria-label={`${name}: one less`}>−</button>
      <input type="number" inputMode="numeric" min="0" max={most} value={value} aria-label={`${name}, pieces`} onChange={(event) => onChange(Number(event.target.value) || 0)} />
      <button type="button" onClick={() => onChange(value + 1)} disabled={value >= most} aria-label={`${name}: one more`}>+</button>
    </div>
  )
}
