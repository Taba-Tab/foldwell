/** From the plan to the payment: details, contract, deposit. One step at a time, and the plan always beside it. */

import { type ReactNode, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'

import { post } from '@/api/client'
import { type Booking as Facts, type BookingStep, clockOf, dayOf } from '@/api/orders'
import { dollars, longDay } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Check, Input, Select, read, useForm } from '@/components/Fields'
import { ProblemNote, problemOf } from '@/components/Notice'
import { OrderBlock } from '@/components/OrderBlock'
import { CrewFields, GROUNDS, WhenFields, placeOf } from '@/components/PlaceFields'
import { PlanDrawing } from '@/components/PlanDrawing'
import { PriceTable } from '@/components/PriceTable'
import { Signature, type SignatureLines } from '@/components/Signature'
import type { Tone } from '@/components/State'

const STEPS: [BookingStep, string][] = [['details', 'Your details'], ['contract', 'Contract'], ['pay', 'Payment']]

export function Booking() {
  const { code = '' } = useParams()
  const found = useRead<Facts>(`/bookings/${code}`)
  return <div className="paper-page"><Loaded from={found}>{(booking) => <Steps booking={booking} />}</Loaded></div>
}

function stateOf(booking: Facts): { tone: Tone; text: string } | undefined {
  if (booking.step === 'paid_too_late') return { tone: 'act', text: 'Needs a call' }
  return booking.state === 'held' && booking.held_until ? { tone: 'wait', text: `Held until ${clockOf(booking.held_until)}` } : undefined
}

export function BesidePlan({ booking, children }: { booking: Facts; children?: ReactNode }) {
  const due = booking.due
  return (
    <aside className="beside-plan">
      <PlanDrawing pieces={booking.plan.document.pieces} models={booking.plan.document.models} label={`Plan from above. ${booking.plan.words}`} measures />
      <OrderBlock order={booking} plan={booking.plan} state={stateOf(booking)} second={{ name: due?.purpose === 'full' ? 'Due now' : 'Deposit', amount: due?.amount ?? booking.plan.price.deposit }} />
      {children}
    </aside>
  )
}

function Steps({ booking }: { booking: Facts }) {
  const { step } = booking
  const [again, setAgain] = useState(false)
  if (!booking.is_mine) return <SomebodyElse booking={booking} />
  if (step === 'quote') return <Moved to={`/quote/${booking.code}`} />
  if (step === 'booked') return <Finished booking={booking} />
  if (step === 'expired' || step === 'cancelled' || step === 'paid_too_late') return <Over booking={booking} />
  const shown = again ? 'details' : step
  const now = STEPS.findIndex(([name]) => name === shown)
  return (
    <div className="booking">
      <header className="page-head">
        <h1>{shown === 'pay' ? 'Pay, and the date is yours.' : shown === 'contract' ? 'Read it once, then sign.' : 'Who are we building for?'}</h1>
        <ol className="book-steps">
          {STEPS.map(([name, text], i) => <li key={name} className={i < now ? 'is-done' : i === now ? 'is-now' : ''} aria-current={i === now ? 'step' : undefined}><span>{i + 1}</span> {text}</li>)}
        </ol>
        {booking.held_until && <p className="held">Everything on the plan is held for you until {clockOf(booking.held_until)}. If it takes longer, your plan stays, and you can book it again.</p>}
      </header>
      <div className="booking-main">
        {shown === 'details' && <DetailsForm booking={booking} onDone={() => setAgain(false)} />}
        {shown === 'contract' && <ContractForm booking={booking} onDetails={() => setAgain(true)} />}
        {shown === 'pay' && <Payment booking={booking} />}
      </div>
      <BesidePlan booking={booking}>
        {booking.plan_code && <p className="fine"><a href={`/plan/${booking.plan_code}`}>Change the plan</a> before you sign. It keeps this order.</p>}
      </BesidePlan>
    </div>
  )
}

const Moved = ({ to }: { to: string }) => {
  useEffect(() => location.replace(to), [to])
  return null
}

// -------------------------------------------------------------- step 1

function Example({ children, onClick }: { children: string; onClick: () => void }) {
  return <p className="example-help">This is a demo, so nobody has to type. <button type="button" className="small-button" onClick={onClick}>{children}</button></p>
}

function DetailsForm({ booking, onDone }: { booking: Facts; onDone: () => void }) {
  const [isExample, setExample] = useState(false)
  const details = isExample ? booking.example?.details : booking.details
  const place = details?.place ?? {}
  const saved = useSend((body: unknown) => post<Facts>(`/bookings/${booking.code}/details`, body))
  const { errors, problem, isBusy, form } = useForm(async (values) => {
    const text = (name: string) => read(values, name)
    await saved.mutateAsync({
      name: text('name'), email: text('email'), phone: text('phone'), company_name: text('company_name'), title: text('title'), address: text('address'), ground: text('ground'),
      place: placeOf(values),
    })
    onDone()
  })
  const zip = booking.plan.document.answers.zip
  return (
    <form {...form} className="form" key={isExample ? 'example' : 'own'}>
      {booking.example && !isExample && <Example onClick={() => setExample(true)}>Fill in an example</Example>}
      {problem && !Object.keys(problem.fields).length && <ProblemNote problem={problem} />}
      <fieldset>
        <legend>You</legend>
        <Input label="Your name" name="name" errors={errors} required autoComplete="name" defaultValue={details?.name} />
        <div className="two-fields">
          <Input label="Email" name="email" type="email" errors={errors} required autoComplete="email" defaultValue={details?.email} help="For the contract and the link to your event." />
          <Input label="Phone" name="phone" type="tel" errors={errors} required autoComplete="tel" pattern="[0-9+\(\) .x\-]{7,40}" data-wrong="Digits, please, for example (619) 555-0117." defaultValue={details?.phone} help="The crew calls from the road." />
        </div>
        <div className="two-fields">
          <Input label="Name of the event" name="title" errors={errors} isOptional maxLength={80} defaultValue={details?.title === booking.plan.title ? '' : details?.title} placeholder={booking.plan.title} />
          <Input label="Company or school" name="company_name" errors={errors} isOptional autoComplete="organization" maxLength={120} defaultValue={details?.company_name} />
        </div>
      </fieldset>
      <fieldset>
        <legend>The place</legend>
        <div className="two-fields wide-first">
          <Input label="Street and town" name="address" errors={errors} required autoComplete="street-address" minLength={6} data-wrong="Street and number, please." defaultValue={details?.address} help={`The price of the delivery is for ${booking.plan.price.zone}, ZIP ${zip}.`} />
          <Select label="Ground" name="ground" errors={errors} options={GROUNDS} defaultValue={details?.ground ?? booking.plan.document.answers.ground} help="Tents need stakes or weights." />
        </div>
        <WhenFields place={place} errors={errors} options={booking.options ?? {}} delivery={booking.delivery_day} pickup={booking.pickup_day} />
      </fieldset>
      <fieldset>
        <legend>For the crew</legend>
        <p className="fine">Short answers are fine. Empty means there is nothing to know.</p>
        <CrewFields place={place} errors={errors} />
      </fieldset>
      <button className="button" disabled={isBusy}>{isBusy ? 'One moment' : 'Go on to the contract'}</button>
    </form>
  )
}

// -------------------------------------------------------------- step 2

export function ContractForm({ booking, onDetails, onSigned }: { booking: Facts; onDetails?: () => void; onSigned?: () => void }) {
  const [lines, setLines] = useState<SignatureLines>([])
  const [example, setExample] = useState('')
  const signed = useSend((body: unknown) => post<Facts>(`/bookings/${booking.code}/sign`, body), () => onSigned?.())
  const { errors, problem, isBusy, form } = useForm(async (values) => {
    await signed.mutateAsync({ name: read(values, 'name'), signature: lines, accepted: true })
  })
  const details = booking.details!
  return (
    <form {...form} className="form contract">
      {problem && <ProblemNote problem={problem} />}
      <dl className="plain-facts">
        <div><dt>Customer</dt><dd>{details.name}{details.company_name && `, ${details.company_name}`}</dd></div>
        <div><dt>Place</dt><dd>{details.address}, on {details.ground}</dd></div>
        <div><dt>At your place</dt><dd>{longDay(booking.delivery_day)} to {longDay(booking.pickup_day)}</dd></div>
      </dl>
      {onDetails && <p><button type="button" className="text-button" onClick={onDetails}>Correct these details</button></p>}
      <h2>What we bring, and what it costs</h2>
      <PriceTable price={booking.plan.price} />
      <h2>What we agree on</h2>
      <dl className="terms">
        {booking.terms?.map(({ title, text }) => (
          <div key={title}>
            <dt>{title}</dt>
            <dd>{text}{booking.permit?.text === text && <> <a href={booking.permit.link} target="_blank" rel="noreferrer">What the City of San Diego asks for (PDF)</a></>}</dd>
          </div>
        ))}
      </dl>
      <fieldset className="sign-here">
        <legend className="hidden">Your signature</legend>
        <h2>Sign</h2>
        {booking.example && !example && <Example onClick={() => { setExample(details.name); setLines(booking.example!.signature) }}>Fill in name and signature</Example>}
        <Input key={example} label="Type your full name" name="name" errors={errors} required minLength={2} autoComplete="name" defaultValue={example} help="Your typed name is your signature. Drawing it below is only for people who like it." />
        <Signature lines={lines} onChange={setLines} />
        <Check label="I have read the plan, the list and what we agree on. I want this." name="accepted" errors={errors} required />
      </fieldset>
      <button className="button" disabled={isBusy}>{isBusy ? 'One moment' : 'Sign the contract'}</button>
      <p className="fine">You get the signed contract as a PDF. We keep it with a fingerprint, so nobody can change it later without being noticed.</p>
    </form>
  )
}

// -------------------------------------------------------------- step 3

function Payment({ booking }: { booking: Facts }) {
  const due = booking.due!
  const isAhead = Date.parse(booking.free_until!) > Date.now()
  const [problem, setProblem] = useState<ReturnType<typeof problemOf> | null>(null)
  const [isBusy, setBusy] = useState(false)
  useEffect(() => {
    const show = () => setBusy(false)
    addEventListener('pageshow', show)
    return () => removeEventListener('pageshow', show)
  }, [])
  async function pay(): Promise<void> {
    setBusy(true)
    setProblem(null)
    try {
      location.assign((await post<{ url: string }>(`/bookings/${booking.code}/pay`)).url)
    } catch (error) {
      setProblem(problemOf(error))
      setBusy(false)
    }
  }
  return (
    <div className="form pay-step">
      {problem && <ProblemNote problem={problem} />}
      <p className="pay-now">{dollars(due.amount)}</p>
      <p className="lead">{Number(due.rest) > 0 ? <>This is the deposit. The rest of {dollars(due.rest)} is due on {longDay(booking.due_on)}.</> : <>The event is close, so everything is due now.</>}</p>
      <button type="button" className="button" disabled={isBusy} onClick={() => void pay()}>{isBusy ? 'Opening the payment page' : `Pay ${dollars(due.amount)}`}</button>
      <p>You pay on the page of our payment service, and your card number never reaches us. As soon as the payment arrives, the date is yours and the confirmation is on its way.</p>
      {booking.contract && <p className="fine">Signed by {booking.contract.signer} on {dayOf(booking.contract.signed_at)}.</p>}
      {isAhead && <p className="fine">Changed your mind? Until {longDay(booking.free_until!)} you get everything back.</p>}
    </div>
  )
}

// -------------------------------------------------------------- everything else

function Finished({ booking }: { booking: Facts }) {
  return (
    <div className="booking">
      <header className="page-head">
        <h1>{longDay(booking.event_date).split(',').slice(0, 2).join(',')} is yours.</h1>
        <p className="lead">Everything on the plan is reserved. {booking.money?.words}</p>
      </header>
      <div className="booking-main form">
        <p><Link className="button" to={`/portal/events/${booking.id}`}>Open my event</Link></p>
        <p>On that page you find your documents, pay the rest, write to us and change the plan.</p>
      </div>
      <BesidePlan booking={booking} />
    </div>
  )
}

function Over({ booking }: { booking: Facts }) {
  const again = useSend(() => post<{ code: string }>('/bookings', { plan: booking.plan_code }), ({ code }) => location.assign(`/booking/${code}`))
  const back = useSend(() => post<Facts>(`/bookings/${booking.code}/cancel`, { expected_refund: booking.cancel?.refund }))
  const problem = again.error ?? back.error
  return (
    <div className="booking">
      <header className="page-head">
        <h1>{booking.step === 'expired' ? 'The time to pay is over.' : booking.step === 'cancelled' ? 'This booking is cancelled.' : 'Your payment came a little too late.'}</h1>
        {booking.step === 'expired' && <p className="lead">The pieces are free for others again, but your plan is still here. Nothing was paid.</p>}
        {booking.step === 'cancelled' && <p className="lead">{booking.money?.words} Your plan stays, if you want to start again.</p>}
        {booking.step === 'paid_too_late' && (
          <p className="lead">The time to hold your plan was over, and something on it is taken now. We have your {dollars(booking.money?.paid ?? 0)}, and nothing is lost. We will call you today with other pieces. Or take your money back right now.</p>
        )}
      </header>
      <div className="booking-main form">
        {problem && <ProblemNote problem={problemOf(problem)} />}
        {booking.step === 'paid_too_late' ? (
          <p className="dialog-buttons">
            <button type="button" className="button" disabled={back.isPending} onClick={() => back.mutate(undefined)}>Give me {dollars(booking.cancel?.refund ?? 0)} back</button>
            <a className="plain-link" href={`tel:${booking.business.phone}`}>Call us at {booking.business.phone}</a>
          </p>
        ) : booking.plan_code && (
          <p className="dialog-buttons">
            <button type="button" className="button" disabled={again.isPending} onClick={() => again.mutate(undefined)}>Book it again</button>
            <a className="plain-link" href={`/plan/${booking.plan_code}`}>Look at the plan first</a>
          </p>
        )}
      </div>
      <BesidePlan booking={booking} />
    </div>
  )
}

function SomebodyElse({ booking }: { booking: Facts }) {
  return (
    <div className="booking">
      <header className="page-head">
        <h1>{booking.plan.title} for {booking.guests}</h1>
        <p className="lead">This booking was started in another browser. Name, address and contract stay there.</p>
      </header>
      <div className="booking-main form">
        <p>Is it yours? <Link to="/portal">Sign in with a link by email</Link>, and you can go on here.</p>
        <PriceTable price={booking.plan.price} />
      </div>
      <BesidePlan booking={booking} />
    </div>
  )
}
