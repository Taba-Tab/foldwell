/** A quote by the office: the same planner as on the website, plus the customer and a possible discount. */

import '@/planner/bench.css'

import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { get, post } from '@/api/client'
import type { CustomerDetail } from '@/api/company'
import { type OfficeOrder, addDays } from '@/api/office'
import { type Answers, type PlanView, dollars } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Area, Input, useForm } from '@/components/Fields'
import { useLight, useMedia } from '@/components/hooks'
import { ProblemNote, problemOf } from '@/components/Notice'
import { TitleBlock } from '@/components/TitleBlock'
import type { PlanDocument } from '@/plan/types'
import { LEAST, MOST, NO_ZIP, Sentence } from '@/planner/Sentence'
import { Workbench } from '@/planner/Workbench'
import type { CatalogGroup } from '@/planner/kits'
import { type Look, usePlan } from '@/planner/usePlan'

export interface QuoteStart {
  /** A finished drawing, for example the one of a message */
  document?: PlanDocument
  inquiry?: number
  name?: string
  email?: string
  phone?: string
  reply?: string
}

/** A Saturday about four months ahead */
function usualDay(): string {
  const day = addDays(new Date().toISOString().slice(0, 10), 120)
  return addDays(day, (6 - new Date(`${day}T00:00:00Z`).getUTCDay() + 7) % 7)
}

export function QuoteBench({ start }: { start: QuoteStart }) {
  const [first, setFirst] = useState<PlanView | null>(null)
  const [error, setError] = useState<unknown>(null)
  useEffect(() => {
    const stop = new AbortController()
    const usual = { kind: 'garden-wedding', guests: 100, event_date: usualDay(), zip: '92024' }
    const drawing = start.document ? post<PlanView>('/office/orders/look?versions=true', { document: start.document }, stop.signal) : post<PlanView>('/plans/draw', usual, stop.signal)
    drawing.then(setFirst).catch((problem: unknown) => { if (!stop.signal.aborted) setError(problem) })
    return () => stop.abort()
  }, [])
  if (error) return <ProblemNote problem={problemOf(error)} />
  return first ? <Bench first={first} start={start} /> : <p className="app-wait" role="status">One moment.</p>
}

function Bench({ first, start }: { first: PlanView; start: QuoteStart }) {
  const go = useNavigate()
  const [discount, setDiscount] = useState('0')
  const percent = Math.min(100, Math.max(0, Number(discount) || 0))
  const look: Look = useCallback((document, signal, versions) => post<PlanView>(`/office/orders/look?versions=${versions}`, { document, discount: percent }, signal), [percent])
  const plan = usePlan(first, look, { always: percent > 0 })
  const [groups, setGroups] = useState<CatalogGroup[]>([])
  const isNarrow = useMedia('(max-width: 960px)')
  const mode = useLight()
  const { view, answers } = plan
  const hasZip = answers.zip !== NO_ZIP
  useEffect(() => { plan.again() }, [look])
  useEffect(() => { void get<{ groups: CatalogGroup[] }>('/catalog').then((found) => setGroups(found.groups)).catch(() => undefined) }, [])
  const change = useCallback((changes: Partial<Answers>) => plan.answer(changes, plan.document.touched), [plan])
  const saving = useSend((body: unknown) => post<OfficeOrder>('/office/orders', body), (order) => { void go(`/office/orders/${order.id}`) })
  const { form, errors, problem, isBusy } = useForm(async (fields) => {
    const values = Object.fromEntries([...fields].map(([name, value]) => [name, String(value).trim()]))
    await saving.mutateAsync({ ...values, discount: percent, document: plan.document, ...(start.inquiry && { inquiry: start.inquiry }) })
  })
  return (
    <div className="change-page">
      <Workbench
        plan={plan} groups={groups} mode={mode} isNarrow={isNarrow} onAnswer={change} heading={<Sentence answers={answers} onAnswer={change} />}
        messages={(
          <>
            {plan.problem && <ProblemNote problem={plan.problem} />}
            {!view.availability.free && <p className="notice notice-act">{view.availability.message}</p>}
            {view.day_problem && <p className="notice notice-act">{view.day_problem}</p>}
            {!view.price.delivery_known && <p className="notice">{hasZip ? `Our trucks do not drive to ${answers.zip}, so this quote cannot be sent.` : 'The ZIP code of the place is missing. Without it there is no delivery price, and the quote cannot be sent.'}</p>}
          </>
        )}
        first={{
          name: 'Customer',
          content: (
            <form className="form quote-form" id="quote-form" {...form}>
              {problem && <ProblemNote problem={problem} />}
              <Input label="Name" name="name" errors={errors} required minLength={2} maxLength={120} defaultValue={start.name} />
              <Input label="Email" name="email" type="email" errors={errors} required maxLength={200} defaultValue={start.email} />
              <div className="two-fields">
                <Input label="Phone" name="phone" type="tel" errors={errors} maxLength={40} defaultValue={start.phone} />
                <Input label="Name of the event" name="title" errors={errors} maxLength={80} placeholder={view.title} />
              </div>
              <Area label="Words for the email" isOptional name="reply" errors={errors} maxLength={4000} rows={start.reply ? 9 : 4} defaultValue={start.reply} />
              <div className="two-fields">
                <Input label="Discount in %" name="discount" type="number" errors={errors} min="0" max="100" step="0.5" value={discount} onChange={(event) => setDiscount(event.target.value)} />
                {percent > 0 && <Input label="Reason of the discount" name="discount_reason" errors={errors} required minLength={3} maxLength={300} />}
              </div>
            </form>
          ),
        }}
        under={<div className="under-block"><Link to={start.inquiry ? `/office/inbox/${start.inquiry}` : '/office/orders'}>{start.inquiry ? 'Back to the message' : 'Back without saving'}</Link></div>}
        block={(
          <TitleBlock
            name="New quote" title={view.title} scale={view.scale} date={answers.event_date} guests={answers.guests} tent={view.tent} total={view.price.total}
            totalName={percent > 0 ? `With ${percent}% discount and tax` : 'Everything, with tax'} second={{ name: 'Deposit', amount: view.price.deposit }}
            state={view.availability.free ? { tone: 'ok', text: 'Free that day' } : { tone: 'act', text: 'Not free that day' }}
            onGuests={(by) => change({ guests: Math.min(MOST, Math.max(LEAST, answers.guests + by)) })}
          >
            <button form="quote-form" className="button button-block button-blue" disabled={plan.isWaiting || isBusy || !view.price.delivery_known}>{isBusy ? 'One moment' : 'Send the quote'}</button>
          </TitleBlock>
        )}
      />
      <p className="hidden" role="status">{`Total ${dollars(view.price.total)}`}</p>
    </div>
  )
}

/** With a known customer (?customer=12) name, email and phone are filled in already. */
export default function NewQuote() {
  const customer = useSearchParams()[0].get('customer')
  const known = useRead<CustomerDetail>(`/office/customers/${customer}`, { on: Boolean(customer) })
  if (!customer) return <QuoteBench start={{}} />
  return <Loaded from={known}>{({ name, email, phone }) => <QuoteBench start={{ name, email, phone }} />}</Loaded>
}
