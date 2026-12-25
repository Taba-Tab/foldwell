/** The planner of the website: four answers, one drawing, and everything that follows from it. */

import { useCallback, useEffect, useMemo, useState } from 'react'

import { ApiError, download, get, post, put } from '@/api/client'
import { type Answers, type PlanView, type WayOut, dollars } from '@/api/plans'
import { Dialog } from '@/components/Dialog'
import { useLight, useMedia } from '@/components/hooks'
import { ProblemNote, problemOf } from '@/components/Notice'
import type { Tone } from '@/components/State'
import { TitleBlock } from '@/components/TitleBlock'

import { LEAST, MOST, Sentence } from './Sentence'
import { Workbench } from './Workbench'
import { type CatalogGroup } from './kits'
import { changesDrawing, lookAtPlan, usePlan } from './usePlan'

type Busy = '' | 'save' | 'book' | 'pdf'

export function Planner({ first, startBooking }: { first: PlanView; startBooking: boolean }) {
  const plan = usePlan(first, lookAtPlan)
  const { view, answers } = plan
  const [saved, setSaved] = useState({ code: first.is_own ? first.code : '', version: first.version, name: first.name, text: first.code ? JSON.stringify(first.document) : '' })
  const [busy, setBusy] = useState<Busy>('')
  const [question, setQuestion] = useState<Partial<Answers> | null>(null)
  const [isSharing, setSharing] = useState(false)
  const [groups, setGroups] = useState<CatalogGroup[]>([])
  const mode = useLight()
  const isNarrow = useMedia('(max-width: 960px)')

  useEffect(() => { void get<{ groups: CatalogGroup[] }>('/catalog').then((found) => setGroups(found.groups)).catch(() => undefined) }, [])
  // The back button can bring this page back exactly as it was left, with a button that still says "One moment".
  useEffect(() => {
    const show = () => setBusy('')
    addEventListener('pageshow', show)
    return () => removeEventListener('pageshow', show)
  }, [])

  /** After changes by hand, nobody loses their layout without being asked. */
  const change = useCallback((changes: Partial<Answers>) => {
    if (plan.document.touched && changesDrawing(changes)) setQuestion(changes)
    else plan.answer(changes)
  }, [plan])

  const isSaved = saved.code !== '' && saved.text === JSON.stringify(plan.document)

  async function save(name = saved.name): Promise<string> {
    if (isSaved && name === saved.name) return saved.code
    const body = { document: plan.document, name, version: saved.version }
    const found = saved.code ? await put<PlanView>(`/plans/${saved.code}`, body) : await post<PlanView>('/plans', body)
    setSaved({ code: found.code, version: found.version, name: found.name, text: JSON.stringify(plan.document) })
    history.replaceState(null, '', `/plan/${found.code}`)
    return found.code
  }

  async function work(what: Busy, action: () => Promise<void>): Promise<void> {
    if (busy) return
    setBusy(what)
    plan.setProblem(null)
    try {
      await action()
    } catch (error) {
      setBusy('')
      // Somebody was faster. The same question again brings the ways out.
      if (error instanceof ApiError && error.problem.code === 'not_free') plan.again()
      plan.setProblem(problemOf(error))
    }
  }

  const book = () => work('book', async () => {
    const { code } = await post<{ code: string }>('/bookings', { plan: await save() })
    location.assign(`/booking/${code}`)
  })
  const share = () => work('save', async () => {
    await save()
    setBusy('')
    setSharing(true)
  })
  const print = () => work('pdf', async () => {
    await download('/plans/pdf', plan.document, `${view.title} for ${answers.guests}, plan.pdf`)
    setBusy('')
  })

  // "Book this plan" on the first page has already said yes to this plan.
  useEffect(() => {
    if (!startBooking) return
    const address = new URL(location.href)
    address.searchParams.delete('book')
    history.replaceState(null, '', address)
    void book()
  }, [])

  const { availability, price } = view
  const canBook = availability.free && price.delivery_known && !view.day_problem
  const state: { tone: Tone; text: string } = !price.delivery_known ? { tone: 'wait', text: 'Outside our area' }
    : view.day_problem ? { tone: 'wait', text: 'Too soon to book online' } : availability.free ? { tone: 'ok', text: 'Free that day' } : { tone: 'act', text: 'Not free that day' }
  const asking = `/contact?${new URLSearchParams({ kind: answers.kind, guests: String(answers.guests), date: answers.event_date, zip: answers.zip, plan: '1' })}`

  return (
    <Workbench
      plan={plan} groups={groups} mode={mode} isNarrow={isNarrow} onAnswer={change}
      heading={<Sentence answers={answers} onAnswer={change} />}
      block={(
        <TitleBlock
          title={view.title} scale={view.scale} date={answers.event_date} guests={answers.guests} tent={view.tent} total={price.total}
          totalName={price.delivery_known ? 'Everything, with tax' : 'Without delivery'} second={{ name: price.pay_all_now ? 'Due now' : 'Deposit', amount: price.deposit }} state={state}
          onGuests={(by) => change({ guests: Math.min(MOST, Math.max(LEAST, answers.guests + by)) })}
        >
          {canBook || !(view.day_problem || !price.delivery_known)
            ? <button type="button" className="button button-block" data-book disabled={!canBook || busy !== '' || plan.isWaiting} onClick={() => void book()}>{busy === 'book' ? 'One moment' : 'Book this plan'}</button>
            : <a className="button button-block" href={asking}>Ask for this plan</a>}
        </TitleBlock>
      )}
      under={(
        <div className="under-block">
          <button type="button" disabled={busy !== ''} onClick={() => void share()}>{busy === 'save' ? 'Saving' : 'Save and share'}</button>
          <button type="button" disabled={busy !== ''} onClick={() => void print()}>{busy === 'pdf' ? 'Printing' : 'Plan as PDF'}</button>
        </div>
      )}
      messages={(
        <>
          {!first.is_own && !saved.code && <p className="notice">This plan was shared with you. Change it as you like: “Save and share” makes it your own.</p>}
          {plan.problem && plan.problem.code !== 'not_free' && <ProblemNote problem={plan.problem} />}
          {!price.delivery_known && <p className="notice notice-act">Our trucks do not drive to {answers.zip}. The price is without delivery. <a href={asking}>Write to us</a>, and we will see what is possible.</p>}
          {view.day_problem && <p className="notice notice-act">{view.day_problem} <a href={asking}>Ask us</a>, sometimes it still works.</p>}
        </>
      )}
      strip={!availability.free && <WaysOut message={availability.message} ways={availability.ways} price={price.total} onTake={(way) => plan.take(way.document)} />}
    >
      {question && (
        <Dialog title="You have changed this plan by hand." onClose={() => setQuestion(null)}>
          <p>Arrange everything again, or keep your layout and add what is missing?</p>
          <div className="dialog-buttons">
            <button type="button" className="button" onClick={() => { plan.answer(question, true); setQuestion(null) }}>Keep my layout</button>
            <button type="button" className="button button-second" onClick={() => { plan.answer(question); setQuestion(null) }}>Arrange again</button>
          </div>
        </Dialog>
      )}
      {isSharing && <Share code={saved.code} name={saved.name} onName={(name) => save(name)} onClose={() => setSharing(false)} />}
    </Workbench>
  )
}

// -------------------------------------------------------------- ways out, sharing

function WaysOut({ message, ways, price, onTake }: { message: string; ways: WayOut[]; price: string; onTake: (way: WayOut) => void }) {
  return (
    <section className="ways" aria-label="Ways out">
      <p className="ways-text">{message}</p>
      {ways.length > 0 ? (
        <ul>
          {ways.map((way) => {
            const more = Number(way.total) - Number(price)
            return (
              <li key={way.kind}>
                <p>{way.text}</p>
                <p className="numbers">{dollars(way.total)} <small>{Math.abs(more) < 0.01 ? 'the same price' : `${dollars(Math.abs(more))} ${more > 0 ? 'more' : 'less'}`}</small></p>
                <button type="button" className="small-button" onClick={() => onTake(way)}>{way.button}</button>
              </li>
            )
          })}
        </ul>
      ) : <p>Please try another day, or <a href="/contact">write to us</a>.</p>}
    </section>
  )
}

function Share({ code, name, onName, onClose }: { code: string; name: string; onName: (name: string) => Promise<string>; onClose: () => void }) {
  const link = `${location.origin}/plan/${code}`
  const [text, setText] = useState(name)
  const [said, setSaid] = useState('')
  const field = useMemo(() => `share-${code}`, [code])
  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(link)
      setSaid('Copied.')
    } catch {
      document.querySelector<HTMLInputElement>(`#${CSS.escape(field)}`)?.select()
      setSaid('Please copy it with Ctrl and C.')
    }
  }
  return (
    <Dialog title="Your plan is saved." onClose={onClose}>
      <p>Whoever has this link can look at the plan and start their own version from it. Nobody can guess it, and nothing is held yet.</p>
      <label className="field"><span>Link</span><input id={field} readOnly value={link} onFocus={(event) => event.target.select()} /></label>
      <div className="dialog-buttons">
        <button type="button" className="button" onClick={() => void copy()}>Copy the link</button>
        <span role="status">{said}</span>
      </div>
      <form className="name-form" onSubmit={(event) => { event.preventDefault(); void onName(text).then(() => setSaid('Name saved.')).catch(() => setSaid('That did not work.')) }}>
        <label className="field"><span>Name of the plan</span><input value={text} maxLength={80} onChange={(event) => setText(event.target.value)} /></label>
        <button className="small-button">Save the name</button>
      </form>
    </Dialog>
  )
}
