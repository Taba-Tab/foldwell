import '@/styles/tokens.css'
import '@/styles/frame.css'
import '@/styles/plan.css'
import '@/styles/parts.css'
import '@/styles/paper.css'
import './office.css'

import { Suspense, lazy } from 'react'
import { BrowserRouter, Link, Route, Routes } from 'react-router'

import type { Session } from '@/api/orders'
import { Loaded, mount, useRead } from '@/components/data'
import { startFrame } from '@/site/frame'

import { Inbox } from './Inbox'
import { Inquiry } from './Inquiry'
import { OrderPage } from './OrderPage'
import { Orders } from './Orders'
import { PageHead, Shell } from './Shell'
import { Invitation, SignIn } from './SignIn'
import { Stock } from './Stock'
import { Today } from './Today'
import { Trucks } from './Trucks'

// These bring the planner with them.
const ChangeOrder = lazy(() => import('./ChangeOrder'))
const NewQuote = lazy(() => import('./NewQuote'))
const QuoteFromMessage = lazy(() => import('./QuoteFromMessage'))
// These are opened a few times a week.
const Catalog = lazy(() => import('./Catalog').then((part) => ({ default: part.Catalog })))
const Website = lazy(() => import('./Website').then((part) => ({ default: part.Website })))
const WebsitePage = lazy(() => import('./Website').then((part) => ({ default: part.WebsitePage })))
const Guide = lazy(() => import('./Guide').then((part) => ({ default: part.Guide })))
const Article = lazy(() => import('./Guide').then((part) => ({ default: part.Article })))
const NewArticle = lazy(() => import('./Guide').then((part) => ({ default: part.NewArticle })))
const Assistant = lazy(() => import('./Assistant').then((part) => ({ default: part.Assistant })))
const Outbox = lazy(() => import('./Outbox').then((part) => ({ default: part.Outbox })))
const Reports = lazy(() => import('./Reports').then((part) => ({ default: part.Reports })))
const Settings = lazy(() => import('./Settings').then((part) => ({ default: part.Settings })))
const Team = lazy(() => import('./Team').then((part) => ({ default: part.Team })))
const System = lazy(() => import('./System').then((part) => ({ default: part.System })))
const Activity = lazy(() => import('./Activity').then((part) => ({ default: part.Activity })))
const Customers = lazy(() => import('./Customers').then((part) => ({ default: part.Customers })))
const Customer = lazy(() => import('./Customers').then((part) => ({ default: part.Customer })))
const ImportStart = lazy(() => import('./Import').then((part) => ({ default: part.ImportStart })))
const ImportPage = lazy(() => import('./Import').then((part) => ({ default: part.ImportPage })))
const Item = lazy(() => import('./Item').then((part) => ({ default: part.Item })))
const NewItem = lazy(() => import('./Item').then((part) => ({ default: part.NewItem })))

function Office() {
  const session = useRead<Session>('/session')
  return (
    <Loaded from={session}>
      {(facts) => (facts.role !== 'office' && facts.role !== 'owner' ? <SignIn isDemo={facts.demo} signedInAs={facts.role === 'visitor' ? '' : facts.name} /> : (
        <Shell session={facts}>
          <Suspense fallback={<p className="app-wait">One moment.</p>}>
            <Routes>
              <Route index element={<Today />} />
              <Route path="inbox" element={<Inbox />} />
              <Route path="inbox/:id" element={<Inquiry />} />
              <Route path="inbox/:id/quote" element={<QuoteFromMessage />} />
              <Route path="orders" element={<Orders />} />
              <Route path="orders/:id" element={<OrderPage />} />
              <Route path="orders/:id/change" element={<ChangeOrder />} />
              <Route path="quote" element={<NewQuote />} />
              <Route path="trucks" element={<Trucks />} />
              <Route path="stock" element={<Stock />} />
              <Route path="catalog" element={<Catalog isOwner={facts.role === 'owner'} />} />
              <Route path="customers" element={<Customers />} />
              <Route path="customers/:id" element={<Customer />} />
              <Route path="outbox" element={<Outbox />} />
              <Route path="guide" element={<Guide isOwner={facts.role === 'owner'} />} />
              {facts.role === 'owner' && <Route path="guide/new" element={<NewArticle />} />}
              {facts.role === 'owner' && <Route path="guide/:id" element={<Article />} />}
              {facts.role === 'owner' && <Route path="assistant" element={<Assistant />} />}
              {facts.role === 'owner' && <Route path="reports" element={<Reports />} />}
              {facts.role === 'owner' && <Route path="settings/:part?" element={<Settings />} />}
              {facts.role === 'owner' && <Route path="team" element={<Team />} />}
              {facts.role === 'owner' && <Route path="system" element={<System />} />}
              {facts.role === 'owner' && <Route path="activity" element={<Activity />} />}
              {facts.role === 'owner' && <Route path="catalog/new" element={<NewItem />} />}
              {facts.role === 'owner' && <Route path="catalog/import" element={<ImportStart />} />}
              {facts.role === 'owner' && <Route path="catalog/import/:id" element={<ImportPage />} />}
              {facts.role === 'owner' && <Route path="website" element={<Website />} />}
              {facts.role === 'owner' && <Route path="website/*" element={<WebsitePage />} />}
              <Route path="catalog/:code" element={<Item isOwner={facts.role === 'owner'} />} />
              <Route path="*" element={<PageHead title="This page does not exist." lead={<Link to="/office">Go to today</Link>} />} />
            </Routes>
          </Suspense>
        </Shell>
      ))}
    </Loaded>
  )
}

startFrame()
mount('office', (
  <BrowserRouter>
    <Routes>
      <Route path="/office/invitation" element={<Invitation />} />
      <Route path="/office/*" element={<Office />} />
    </Routes>
  </BrowserRouter>
))
