/** The crew view. On a phone it fills the screen. On a wide screen the demo puts a phone on the drawing sheet. */

import { type ReactNode, useEffect, useState } from 'react'
import { BrowserRouter, Link, Route, Routes } from 'react-router'

import { clockOf } from '@/api/orders'
import { useMedia } from '@/components/hooks'
import { State } from '@/components/State'

import { DayPage, WhichStop } from './DayPage'
import { Finish, Nobody } from './Finish'
import { SignIn } from './SignIn'
import { StopPage } from './StopPage'
import { Wrong } from './Wrong'
import { type CrewStop, type Report, waiting } from './line'
import { canBlock, phone, usePhone } from './phone'
import { reportWords } from './words'

export const findStop = (id: string | undefined): CrewStop | undefined => phone.state.day?.trips.flatMap((trip) => trip.stops).find((stop) => stop.id === Number(id))

export function App() {
  const { status } = usePhone()
  return (
    <BrowserRouter>
      <Stage>
        {status === 'ready' ? (
          <Routes>
            <Route path="/crew" element={<DayPage />} />
            <Route path="/crew/sent" element={<SentPage />} />
            <Route path="/crew/wrong" element={<WhichStop />} />
            <Route path="/crew/stops/:id" element={<StopPage />} />
            <Route path="/crew/stops/:id/sign" element={<Finish />} />
            <Route path="/crew/stops/:id/nobody" element={<Nobody />} />
            <Route path="/crew/stops/:id/wrong" element={<Wrong />} />
            <Route path="*" element={<DayPage />} />
          </Routes>
        ) : <SignIn />}
      </Stage>
    </BrowserRouter>
  )
}

// -------------------------------------------------------------- the frame

/** Many pickups happen after 10 pm. In the dark the view starts dark, and one tap changes it. */
export function useNight(): [boolean, () => void] {
  // The clock of the company is known after the first answer, so this is asked again with every change on the phone.
  usePhone()
  const [chosen, choose] = useState(() => localStorage.getItem('crew-night'))
  const hour = Number(new Intl.DateTimeFormat('en-US', { timeZone: 'America/Los_Angeles', hour: 'numeric', hourCycle: 'h23' }).format(phone.now()))
  const isNight = chosen ? chosen === '1' : hour >= 20 || hour < 6
  useEffect(() => { document.documentElement.toggleAttribute('data-night', isNight) }, [isNight])
  return [isNight, () => {
    const next = isNight ? '0' : '1'
    localStorage.setItem('crew-night', next)
    choose(next)
  }]
}

function Stage({ children }: { children: ReactNode }) {
  const isWide = useMedia('(min-width: 1000px)')
  const { demo, day } = usePhone()
  const [isNight, toggle] = useNight()
  const app = <div className="crew-app">{children}<button type="button" className="night-switch" aria-pressed={isNight} onClick={toggle}>{isNight ? 'Day colors' : 'Night colors'}</button></div>
  if (!isWide) return app
  return (
    <div className={`crew-stage${demo ? '' : ' is-alone'}`}>
      {demo && (
        <section className="stage-text on-blue">
          <h2>The crew’s phone</h2>
          <p>This is what {day?.member.name.split(' ')[0] ?? 'the crew'} sees on the road: three days of stops, load lists and plans. Never a price.</p>
          <SignalSwitch />
          <p className="fine">You can also switch off your own network, or close this page and open it again. The lists are stored in this browser.</p>
        </section>
      )}
      <div className="phone">{app}</div>
      {demo && <aside className="stage-line on-blue"><h2>What the phone has written down</h2><Line isShort /></aside>}
    </div>
  )
}

export function SignalSwitch() {
  const state = usePhone()
  const { isBlocked } = state
  return (
    <div className="signal-switch">
      <label><input type="checkbox" role="switch" checked={isBlocked} disabled={!canBlock(state)} onChange={(event) => phone.block(event.target.checked)} /> <b>No signal</b></label>
      <p>{isBlocked ? 'Every request of this view is blocked now, like in the hills near Julian. Work goes on. Switch it off, and the line goes out in order.' : 'This switch blocks every request of this view, like in the hills near Julian.'}</p>
    </div>
  )
}

/** The head of every screen: where am I, and what has reached the office? */
export function Screen({ title, lead, back, bar, children }: { title: string; lead?: ReactNode; back?: string; bar?: ReactNode; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} | Foldwell crew`
    document.querySelector('.crew-main')?.scrollTo(0, 0)
  }, [title])
  return (
    <>
      <header className="crew-head">
        {back && <Link className="crew-back" to={back} aria-label="Back"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 4 7 12l8 8" /></svg></Link>}
        <div><h1>{title}</h1>{lead && <p>{lead}</p>}</div>
      </header>
      <SyncStrip />
      <div className="crew-main">{children}</div>
      {bar && <div className="crew-bar">{bar}</div>}
    </>
  )
}

/** Always honest: what is only on this phone, and what the office has. */
function SyncStrip() {
  const { line, day, isReached, isSending, isForgetful, isBlocked } = usePhone()
  const count = waiting(line, day?.member.id ?? 0).length
  const refused = line.some((report) => report.outcome === 'refused')
  const [tone, text] = isForgetful ? ['act', 'This browser cannot store anything. Keep the page open.'] as const
    : refused ? ['act', 'The office could not use one report.'] as const
    : count && isReached && isSending ? ['wait', `Sending ${count === 1 ? 'one report' : `${count} reports`}`] as const
    : count ? ['wait', `${count === 1 ? 'One report is' : `${count} reports are`} saved on this phone${isReached && !isBlocked ? '' : '. No signal'}`] as const
    : isReached ? ['ok', `The office has everything${day ? `, ${clockOf(day.read_at)}` : ''}`] as const
    : ['wait', `No signal. The list is from ${day ? clockOf(day.read_at) : 'before'}`] as const
  return <Link to="/crew/sent" className={`sync-strip is-${tone}`} aria-live="polite"><State tone={tone}>{text}</State></Link>
}

// -------------------------------------------------------------- what has been sent

const OUTCOMES: Record<Report['outcome'], ['ok' | 'wait' | 'act', string]> = {
  waiting: ['wait', 'On this phone'], saved: ['ok', 'In the office'], known: ['ok', 'In the office'], conflict: ['ok', 'In the office, a person compares'], refused: ['act', 'Not accepted'],
}

export function Line({ isShort = false }: { isShort?: boolean }) {
  const { line, day } = usePhone()
  const shown = [...line].sort((a, b) => b.seq - a.seq).slice(0, isShort ? 9 : undefined)
  if (!shown.length) return <p>Nothing yet. Tick something on a load list, and it appears here.</p>
  return (
    <ol className="crew-line">
      {shown.map((report) => {
        const [tone, words] = OUTCOMES[report.outcome]
        return (
          <li key={report.key}>
            <span className="numbers">{clockOf(report.at)}</span>
            <div>
              <b>{reportWords(report, findStop(String(report.stop))?.kind === 'pickup')}</b>
              <span>{report.title}</span>
              {report.message && <span>{report.message}</span>}
              {report.member !== day?.member.id && <span>This report belongs to somebody else, who has to sign in to send it.</span>}
            </div>
            <State tone={tone}>{words}</State>
            {!isShort && report.outcome === 'refused' && <button type="button" className="crew-button" onClick={() => phone.drop(report.key)}>Remove</button>}
          </li>
        )
      })}
    </ol>
  )
}

function SentPage() {
  const { line, day, demo, isSending, isBlocked } = usePhone()
  const isWide = useMedia('(min-width: 1000px)')
  const [isLeaving, setLeaving] = useState(false)
  const count = waiting(line, day?.member.id ?? 0).length
  return (
    <Screen title="On this phone" lead={count ? `${count} waiting for the office` : 'Nothing is waiting'} back="/crew">
      {demo && !isWide && <SignalSwitch />}
      {count > 0 && <button type="button" className="crew-button is-main" disabled={isSending || isBlocked} onClick={() => void phone.talk()}>{isSending ? 'Sending' : 'Send now'}</button>}
      <Line />
      <section className="crew-section">
        <h2>{day?.member.name}</h2>
        <p>The lists of three days are stored on this phone. They disappear after the day, and when you sign out.</p>
        {isLeaving && count > 0 && <p className="notice notice-act" role="alert">{count === 1 ? 'One report has' : `${count} reports have`} not reached the office yet. If you sign out now, they are lost.</p>}
        <button type="button" className="crew-button" onClick={() => { if (count && !isLeaving) setLeaving(true); else void phone.signOut() }}>{isLeaving ? 'Sign out and lose them' : 'Sign out'}</button>
      </section>
    </Screen>
  )
}
