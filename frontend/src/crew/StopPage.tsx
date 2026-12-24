/** One stop: load list, place, plan and photos, with the one next step as a large button at the bottom */

import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { clockOf, minuteText, windowText } from '@/api/orders'
import { dayText } from '@/api/plans'
import { State } from '@/components/State'

import { Screen, findStop } from './App'
import { stopTone } from './DayPage'
import { CountList, LoadList } from './Lists'
import { Photos } from './Photos'
import { SetupPlan } from './SetupPlan'
import { type CrewStop, numbersOf, stateOf } from './line'
import { phone, usePhone } from './phone'
import { GROUND, nextStep, stateWords } from './words'

type Tab = 'list' | 'place' | 'plan' | 'photos'

/** What the crew needs first depends on where the stop stands. */
function usual(stop: CrewStop, state: string): Tab {
  if (state === 'done' || state === 'cancelled') return 'photos'
  if (stop.kind === 'pickup') return state === 'arrived' || state === 'work_done' ? 'list' : 'place'
  return state === 'planned' ? 'list' : state === 'loaded' || state === 'on_the_way' ? 'place' : 'plan'
}

export function StopPage() {
  const { id } = useParams()
  const { line } = usePhone()
  const stop = findStop(id)
  const state = stop ? stateOf(stop, line) : ''
  const [tab, setTab] = useState<Tab | null>(null)
  useEffect(() => setTab(null), [state])
  if (!stop) return <Screen title="This stop is gone" back="/crew"><p className="crew-empty">The office has given it to another truck. What you have reported is not lost.</p></Screen>
  const shown = tab ?? usual(stop, state)
  const tabs: [Tab, string][] = [['list', stop.kind === 'pickup' ? 'Count' : 'Load list'], ['place', 'Place'], ['plan', 'Plan'], ['photos', 'Photos']]
  return (
    <Screen title={stop.title} lead={<>{stop.kind === 'delivery' ? 'Bring' : 'Pick up'}{stop.day === phone.today() ? '' : ` on ${dayText(stop.day)}`}, {windowText(stop.window)}</>} back="/crew" bar={<StepBar stop={stop} state={state} onList={() => setTab('list')} />}>
      <News stop={stop} />
      <Steps stop={stop} state={state} />
      <div className="crew-tabs" role="tablist" aria-label="Parts of this stop">
        {tabs.map(([code, name]) => <button key={code} type="button" role="tab" aria-selected={shown === code} onClick={() => setTab(code)}>{name}</button>)}
      </div>
      <div role="tabpanel">
        {shown === 'list' && (stop.kind === 'pickup' ? <CountList stop={stop} isOpen={state !== 'done'} /> : <LoadList stop={stop} />)}
        {shown === 'place' && <Place stop={stop} />}
        {shown === 'plan' && <SetupPlan stop={stop} />}
        {shown === 'photos' && <Photos stop={stop} />}
      </div>
    </Screen>
  )
}

/** If the office changes a stop after it was opened, the crew sees it before it loads the wrong things. */
function News({ stop }: { stop: CrewStop }) {
  const [seen, setSeen] = useState<Record<string, number>>(() => JSON.parse(localStorage.getItem('crew-seen') ?? '{}'))
  const keep = () => setSeen((old) => { const next = { ...old, [stop.id]: stop.revision }; localStorage.setItem('crew-seen', JSON.stringify(next)); return next })
  const known = seen[stop.id]
  useEffect(() => { if (known === undefined) keep() })
  if (known === undefined || known >= stop.revision) return null
  return <div className="notice crew-news" role="alert"><p><b>The office has changed this stop.</b> Look at the list and the place again.</p><button type="button" className="crew-button" onClick={keep}>Understood</button></div>
}

function Steps({ stop, state }: { stop: CrewStop; state: string }) {
  const steps = stop.kind === 'pickup' ? ['on_the_way', 'arrived', 'work_done', 'done'] : ['loaded', 'on_the_way', 'arrived', 'work_done', 'done']
  const order = ['planned', 'loaded', 'on_the_way', 'arrived', 'work_done', 'done']
  return (
    <div className="crew-steps">
      <State tone={stopTone(state)}>{stateWords(stop, state)}{state === 'done' && stop.signed_by && `, signed by ${stop.signed_by}`}</State>
      <ol aria-hidden="true">{steps.map((step) => <li key={step} className={order.indexOf(state) >= order.indexOf(step) ? 'is-done' : ''} />)}</ol>
    </div>
  )
}

function Place({ stop }: { stop: CrewStop }) {
  const digits = stop.phone.replace(/\D/g, '')
  return (
    <div className="crew-facts">
      <p className="crew-address">{stop.address || stop.place}</p>
      {stop.phone && <a className="crew-button is-main" href={`tel:+1${digits}`}>Call {stop.customer}<small>{stop.phone}</small></a>}
      <dl>
        <div><dt>Time</dt><dd>{windowText(stop.window)}{stop.is_exact ? '. This time is booked as exact.' : ''}{stop.arrive !== null && <small>You should be there at about {minuteText(stop.arrive)}.</small>}</dd></div>
        {stop.notes.map((note) => { const [name, ...rest] = note.split(': '); return <div key={note} className="is-note"><dt>{rest.length ? name : 'Note'}</dt><dd>{rest.length ? rest.join(': ') : name}</dd></div> })}
        <div><dt>Ground</dt><dd>{GROUND[stop.ground] ?? stop.ground}</dd></div>
        {stop.kind === 'delivery' && <div><dt>Tables and chairs</dt><dd>{stop.set_up_furniture ? 'Set them up. It is booked.' : 'Leave them in stacks at the place.'}</dd></div>}
        <div><dt>Guests</dt><dd>{stop.guests}</dd></div>
        <div><dt>Load</dt><dd>{stop.volume.toLocaleString('en-US')} cu ft, {stop.weight.toLocaleString('en-US')} lb</dd></div>
      </dl>
    </div>
  )
}

/** The next step. For a few seconds it can be taken back, and only then it is sent. */
function StepBar({ stop, state, onList }: { stop: CrewStop; state: string; onList: () => void }) {
  const { line } = usePhone()
  const go = useNavigate()
  const [question, setQuestion] = useState('')
  const last = line.findLast((report) => report.stop === stop.id && report.outcome === 'waiting' && !report.tries && ['loaded', 'leave', 'arrive', 'work_done'].includes(report.kind))
  const canUndo = useStillOpen(last?.ready ?? 0)
  const step = nextStep(stop, state)
  useEffect(() => setQuestion(''), [state])

  function doubt(kind: string): string {
    if (kind === 'loaded') {
      const done = numbersOf(stop, line, 'check')
      const open = stop.items.filter((item) => (done[item.code] ?? 0) < item.packs.length)
      return open.length ? `${open.length === 1 ? `${open[0]!.name} is` : `${open.length} lines are`} not ticked yet.` : ''
    }
    if (kind === 'work_done' && stop.kind === 'pickup') {
      const counted = numbersOf(stop, line, 'count')
      const open = stop.items.filter((item) => !counted[item.code])
      return open.length ? `${open.length === 1 ? `${open[0]!.name} is` : `${open.length} lines are`} not counted yet.` : ''
    }
    return ''
  }
  function press(isSure = false): void {
    const [kind] = step!
    if (kind === 'sign') return void go(`/crew/stops/${stop.id}/sign`)
    const open = isSure ? '' : doubt(kind)
    if (open) setQuestion(open)
    else phone.report(stop, kind)
  }
  return (
    <>
      {question && (
        <div className="crew-question" role="alert">
          <p>{question}</p>
          <div><button type="button" className="crew-button" onClick={() => { setQuestion(''); onList() }}>Show the list</button><button type="button" className="crew-button" onClick={() => press(true)}>Go on anyway</button></div>
        </div>
      )}
      {canUndo && last && <p className="crew-undo">Written down at {clockOf(last.at)}. <button type="button" className="text-button" onClick={() => phone.drop(last.key)}>Take it back</button></p>}
      <div className="crew-bar-buttons">
        <Link className="crew-button is-wrong" to={`/crew/stops/${stop.id}/wrong`}>Something is wrong</Link>
        {step && !question && <button type="button" className="crew-button is-main is-step" onClick={() => press()}>{step[1]}</button>}
        {!step && <Link className="crew-button is-step" to="/crew">All stops</Link>}
      </div>
    </>
  )
}

function useStillOpen(until: number): boolean {
  const [, tick] = useState(0)
  useEffect(() => {
    const left = until - Date.now()
    if (left <= 0) return
    const timer = setTimeout(() => tick((n) => n + 1), left + 20)
    return () => clearTimeout(timer)
  }, [until])
  return until > Date.now()
}
