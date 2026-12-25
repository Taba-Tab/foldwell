/** The frame of the office: where to go, how much is waiting there, and who is signed in. */

import { type ReactNode, useEffect, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router'

import { post } from '@/api/client'
import type { Today } from '@/api/office'
import type { Session } from '@/api/orders'
import { useRead } from '@/components/data'
import { Guard } from '@/components/Guard'

type Place = [path: string, name: string]
const DAILY: Place[] = [['/office', 'Today'], ['/office/inbox', 'Inbox'], ['/office/orders', 'Orders'], ['/office/trucks', 'Trucks'], ['/office/stock', 'Stock']]
const COMPANY: Place[] = [['/office/catalog', 'Catalog'], ['/office/customers', 'Customers'], ['/office/guide', 'Guide'], ['/office/outbox', 'Emails']]
const OWNER: Place[] = [['/office/reports', 'Reports'], ['/office/website', 'Website'], ['/office/assistant', 'Assistant'], ['/office/settings', 'Settings'], ['/office/team', 'Team'], ['/office/activity', 'Activity'], ['/office/system', 'System']]

export function Shell({ session, children }: { session: Session; children: ReactNode }) {
  const [isOpen, setOpen] = useState(false)
  const { pathname } = useLocation()
  const today = useRead<Today>('/office/today', { every: 30_000 })
  const waiting: Record<string, number> = {
    '/office': today.data?.now.length ?? 0,
    '/office/inbox': today.data?.now.filter((task) => task.kind === 'inquiry').length ?? 0,
  }
  useEffect(() => {
    setOpen(false)
    scrollTo(0, 0)
  }, [pathname])

  const links = (name: string, places: Place[]) => (
    <ul aria-label={name}>
      {places.map(([path, text]) => (
        <li key={path}>
          <NavLink to={path} end={path === '/office'}>{text}{Boolean(waiting[path]) && <b className="count"><span className="hidden">, waiting: </span>{waiting[path]}</b>}</NavLink>
        </li>
      ))}
    </ul>
  )
  async function signOut(): Promise<void> {
    await post('/session/logout')
    location.assign(session.demo ? '/' : '/office')
  }
  return (
    <div className="office-frame">
      <header className={`rail${isOpen ? ' is-open' : ''}`}>
        <Link className="wordmark" to="/office" aria-label="Foldwell office, today">Foldwell</Link>
        <button type="button" className="small-button rail-toggle" aria-expanded={isOpen} aria-controls="office-menu" onClick={() => setOpen(!isOpen)}>Menu</button>
        <nav id="office-menu" aria-label="Office">
          {links('Daily work', DAILY)}
          {links('Company', COMPANY)}
          {session.role === 'owner' && links('Owner', OWNER)}
        </nav>
        <div className="rail-person">
          <p><b>{session.name}</b><br />{session.role === 'owner' ? 'Owner' : 'Office'}</p>
          <button type="button" className="text-button" onClick={() => void signOut()}>Sign out</button>
        </div>
      </header>
      <div className="desk"><Guard key={pathname}>{children}</Guard></div>
    </div>
  )
}

/** The head of a page: what it is, one sentence, and its tools. */
export function PageHead({ title, lead, children }: { title: string; lead?: ReactNode; children?: ReactNode }) {
  useEffect(() => { document.title = `${title} | Foldwell office` }, [title])
  return (
    <header className="desk-head">
      <div><h1>{title}</h1>{lead && <p className="desk-lead">{lead}</p>}</div>
      {children && <div className="desk-tools">{children}</div>}
    </header>
  )
}

/** Buttons that belong to pages. Nothing here is printed on paper. */
export const Pages = ({ page, pages, onPage }: { page: number; pages: number; onPage: (page: number) => void }) =>
  pages > 1 ? (
    <nav className="pages" aria-label="Pages">
      <button type="button" className="small-button" disabled={page <= 1} onClick={() => onPage(page - 1)}>Back</button>
      <span className="numbers">Page {page} of {pages}</span>
      <button type="button" className="small-button" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
    </nav>
  ) : null
