/** Another drawing for an order that exists already. Portal and office use it, each with its own question to the server. */

import './bench.css'

import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'

import { get, post } from '@/api/client'
import type { ChangeView, OrderFacts } from '@/api/orders'
import { type Answers, dollars, longDay } from '@/api/plans'
import { DifferenceList } from '@/components/Difference'
import { useLight, useMedia } from '@/components/hooks'
import { ProblemNote, problemOf } from '@/components/Notice'
import { TitleBlock } from '@/components/TitleBlock'
import type { PlanDocument } from '@/plan/types'

import { Workbench } from './Workbench'
import type { CatalogGroup } from './kits'
import { type Look, usePlan } from './usePlan'

interface Props {
  order: OrderFacts
  /** The address that compares a drawing with the order */
  look: string
  /** Something more that the server needs for the price, for example another discount */
  extra?: object
  start: PlanDocument
  title: string
  back: string
  /** Fields below the difference */
  fields: ReactNode
  button: string
  /** A change of something else than the drawing, so that the button works */
  hasMore?: boolean
  isBusy: boolean
  onSend: (document: PlanDocument) => void
  messages?: ReactNode
}

/** The drawing needs a first look, because its price follows what was agreed for this order. */
export function OrderBench(props: Props) {
  const { look: address, start, extra } = props
  const look: Look<ChangeView> = useCallback((document, signal) => post<ChangeView>(address, { document, ...extra }, signal), [address, extra])
  const [first, setFirst] = useState<ChangeView | null>(null)
  const [error, setError] = useState<unknown>(null)
  useEffect(() => {
    const stop = new AbortController()
    look(start, stop.signal, false).then(setFirst).catch((problem: unknown) => { if (!stop.signal.aborted) setError(problem) })
    return () => stop.abort()
  }, [])
  if (error) return <div className="paper-page"><ProblemNote problem={problemOf(error)} /></div>
  return first ? <Bench {...props} first={first} lookAt={look} /> : <p className="app-wait" role="status">One moment.</p>
}

function Bench({ order, title, back, fields, button, hasMore = false, isBusy, onSend, messages, first, lookAt }: Props & { first: ChangeView; lookAt: Look<ChangeView> }) {
  const plan = usePlan(first, lookAt, { always: true, hasVersions: false })
  const [groups, setGroups] = useState<CatalogGroup[]>([])
  const isNarrow = useMedia('(max-width: 960px)')
  const mode = useLight()
  useEffect(() => { void get<{ groups: CatalogGroup[] }>('/catalog').then((found) => setGroups(found.groups)).catch(() => undefined) }, [])
  useEffect(() => { plan.again() }, [lookAt])
  const { view, answers } = plan
  const more = Number(view.more)
  const change = (changes: Partial<Answers>) => plan.answer(changes, true)
  return (
    <div className="change-page">
      <Workbench
        plan={plan} groups={groups} mode={mode} isNarrow={isNarrow} onAnswer={change}
        heading={<h1 className="change-title">{title}</h1>}
        messages={(
          <>
            {plan.problem && <ProblemNote problem={plan.problem} />}
            {messages}
            {!view.availability.free && <p className="notice notice-act">{view.availability.message}</p>}
            <div className="difference">
              <h2>{more === 0 ? 'The price stays the same.' : `${dollars(Math.abs(more))} ${more > 0 ? 'more' : 'less'} than now`}</h2>
              {plan.isChanged && <DifferenceList items={view.items} />}
              {fields}
            </div>
          </>
        )}
        under={<div className="under-block"><Link to={back}>Back without saving</Link></div>}
        block={(
          <TitleBlock
            name={`Order F-${order.number}`} title={order.title} scale={view.scale} date={answers.event_date} guests={answers.guests} tent={view.tent} total={view.new_total}
            second={{ name: 'Until now', amount: view.old_total }} state={view.availability.free ? { tone: 'ok', text: 'Free that day' } : { tone: 'act', text: 'Not free that day' }}
            onGuests={(by) => change({ guests: Math.min(300, Math.max(10, answers.guests + by)) })}
          >
            <button type="button" className="button button-block" disabled={!(plan.isChanged || hasMore) || plan.isWaiting || isBusy} onClick={() => onSend(plan.document)}>{isBusy ? 'One moment' : button}</button>
          </TitleBlock>
        )}
      />
      <p className="hidden" role="status">{`Event on ${longDay(answers.event_date)}`}</p>
    </div>
  )
}
