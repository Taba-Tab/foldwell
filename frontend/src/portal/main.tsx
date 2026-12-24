import '@/styles/tokens.css'
import '@/styles/frame.css'
import '@/styles/plan.css'
import '@/styles/parts.css'
import '@/styles/paper.css'
import './portal.css'

import { Suspense, lazy } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router'

import type { Session } from '@/api/orders'
import { Loaded, mount, useRead } from '@/components/data'
import { startFrame } from '@/site/frame'

import { Booking } from './Booking'
import { EventPage } from './EventPage'
import { Events } from './Events'
import { Mailbox } from './Mailbox'
import { Quote } from './Quote'
import { OpenLink, SignIn } from './SignIn'
import { ThankYou } from './ThankYou'

const ChangePlan = lazy(() => import('./ChangePlan'))

function Portal() {
  const session = useRead<Session>('/session')
  return (
    <Loaded from={session}>
      {(facts) => (facts.customer_id === null ? <SignIn isDemo={facts.demo} /> : (
        <Suspense fallback={<p className="app-wait">One moment.</p>}>
          <Routes>
            <Route path="events/:id" element={<EventPage />} />
            <Route path="events/:id/change" element={<ChangePlan />} />
            <Route path="*" element={<Events session={facts} />} />
          </Routes>
        </Suspense>
      ))}
    </Loaded>
  )
}

startFrame()
mount('portal', (
  <BrowserRouter>
    <Routes>
      <Route path="/booking/:code" element={<Booking />} />
      <Route path="/booking/:code/thank-you" element={<ThankYou />} />
      <Route path="/quote/:code" element={<Quote />} />
      <Route path="/mailbox" element={<Mailbox />} />
      <Route path="/portal/open" element={<OpenLink />} />
      <Route path="/portal/*" element={<Portal />} />
    </Routes>
  </BrowserRouter>
))
