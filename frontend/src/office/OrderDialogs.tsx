/** The windows of the order page. Each one does exactly one thing. */

import { useQuery } from '@tanstack/react-query'
import { useRef } from 'react'

import { post } from '@/api/client'
import type { OfficeOrder } from '@/api/office'
import type { ChangeFacts, ChangeView } from '@/api/orders'
import { dollars } from '@/api/plans'
import { Loaded, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { DifferenceList } from '@/components/Difference'
import { Area, Input, read } from '@/components/Fields'
import { PlanDrawing } from '@/components/PlanDrawing'
import { CrewFields, WhenFields, placeOf } from '@/components/PlaceFields'

import { useOrderForm } from './order'

interface Props { order: OfficeOrder; onClose: () => void }

export function EditContact({ order, onClose }: Props) {
  const customer = order.contact ?? order.customer!
  const { errors, isBusy, form, note } = useOrderForm(order, 'contact', (values, revision) => ({
    name: read(values, 'name'), phone: read(values, 'phone'), company_name: read(values, 'company_name'), address: read(values, 'address'), title: read(values, 'title'),
    place: placeOf(values), revision,
  }), onClose)
  return (
    <Dialog title="Customer and place" className="dialog-wide" onClose={onClose}>
      <form {...form} className="form">
        {note}
        <div className="two-fields">
          <Input label="Name" name="name" errors={errors} required minLength={2} maxLength={120} defaultValue={customer.name} />
          <Input label="Phone" name="phone" type="tel" errors={errors} required pattern="[0-9+\(\) .x\-]{7,40}" data-wrong="Digits, please, for example (619) 555-0117." defaultValue={customer.phone} />
          <Input label="Company or school" name="company_name" errors={errors} maxLength={120} defaultValue={customer.company_name} />
          <Input label="Name of the event" name="title" errors={errors} required minLength={2} maxLength={80} defaultValue={order.title} />
        </div>
        <Input label="Street and town" name="address" errors={errors} maxLength={200} defaultValue={order.address} help={`The delivery is priced for ZIP ${order.plan.document.answers.zip}. Another town is a change of the plan.`} />
        <WhenFields place={order.place} errors={errors} options={order.options} delivery={order.delivery_day} pickup={order.pickup_day} />
        <CrewFields place={order.place} errors={errors} />
        <div className="dialog-buttons"><button className="button button-blue" disabled={isBusy}>{isBusy ? 'Saving' : 'Save'}</button><button type="button" className="text-button" onClick={onClose}>Close without saving</button></div>
      </form>
    </Dialog>
  )
}

export function CancelOrder({ order, onClose }: Props) {
  const terms = order.cancel!
  const hasMoney = Number(terms.paid) > 0
  const isQuote = order.state === 'quote'
  const { errors, isBusy, form, note } = useOrderForm(order, 'cancel', (values, revision) => ({ reason: read(values, 'reason'), ...(hasMoney && { refund: read(values, 'refund') }), revision }), onClose)
  return (
    <Dialog title={isQuote ? 'End this quote?' : `Cancel F-${order.number}?`} onClose={onClose}>
      <form {...form} className="form">
        {note}
        <p>{hasMoney ? <>{dollars(terms.paid)} are paid. By our terms {dollars(terms.refund)} go back. {terms.reason}</> : 'Nothing is paid, so nothing goes back.'} All pieces are free for others at once, and the customer gets an email.</p>
        {hasMoney && <Input label="This goes back, in dollars" name="refund" type="number" step="0.01" min="0" max={terms.paid} errors={errors} required defaultValue={terms.refund} help="Another amount than in our terms is an exception. The reason below explains it." />}
        <Area label="Why?" name="reason" errors={errors} required minLength={3} maxLength={300} help="It stays in the history of the order." />
        <div className="dialog-buttons"><button className="button" disabled={isBusy}>{isBusy ? 'One moment' : isQuote ? 'End the quote' : 'Cancel the order'}</button><button type="button" className="text-button" onClick={onClose}>Keep it</button></div>
      </form>
    </Dialog>
  )
}

export function SendMoney({ order, onClose }: Props) {
  const { errors, isBusy, form, note } = useOrderForm(order, 'refund', (values) => ({ amount: read(values, 'amount'), reason: read(values, 'reason') }), onClose)
  return (
    <Dialog title="Send money back" onClose={onClose}>
      <form {...form} className="form">
        {note}
        <p>Up to {dollars(order.money.can_refund)} can go back to the card of the customer. The ledger shows it as soon as the payment provider confirms it.</p>
        <Input label="Amount in dollars" name="amount" type="number" step="0.01" min="0.01" max={order.money.can_refund} errors={errors} required />
        <Area label="Why?" name="reason" errors={errors} required minLength={3} maxLength={300} />
        <div className="dialog-buttons"><button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : 'Send it back'}</button><button type="button" className="text-button" onClick={onClose}>Close</button></div>
      </form>
    </Dialog>
  )
}

export function HoldPieces({ order, onClose }: Props) {
  const { errors, isBusy, form, note } = useOrderForm(order, 'hold', (values) => ({ days: Number(read(values, 'days')), reason: read(values, 'reason') }), onClose)
  return (
    <Dialog title="Hold the pieces" onClose={onClose}>
      <form {...form} className="form">
        {note}
        <p>Until then nobody else can book them. Afterwards they are free again by themselves.</p>
        <Input label="Days" name="days" type="number" min="1" max="5" errors={errors} required defaultValue="3" />
        <Input label="Why?" name="reason" errors={errors} required minLength={3} maxLength={300} placeholder="The school board decides on Thursday" />
        <div className="dialog-buttons"><button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : 'Hold them'}</button><button type="button" className="text-button" onClick={onClose}>Close</button></div>
      </form>
    </Dialog>
  )
}

export function SolvePoint({ order, point, onClose }: Props & { point: OfficeOrder['points'][number] }) {
  const text = useRef<HTMLTextAreaElement>(null)
  const solve = useSend((note: string) => post(`/office/points/${point.id}/solve`, { text: note }), onClose)
  const phone = order.customer?.phone
  return (
    <Dialog title="How was it solved?" onClose={onClose}>
      <p>“{point.text}”</p>
      {phone && <p>The customer: <a href={`tel:${phone.replace(/[^+\d]/g, '')}`}>{phone}</a></p>}
      <label className="field"><span>Your note, if you like</span><textarea ref={text} maxLength={1000} /></label>
      <div className="dialog-buttons"><button type="button" className="button button-blue" disabled={solve.isPending} onClick={() => solve.mutate(text.current?.value.trim() ?? '')}>It is solved</button><button type="button" className="text-button" onClick={onClose}>Not yet</button></div>
    </Dialog>
  )
}

/** The wish of a customer: first the difference in items, stock and price, then yes or no. */
export function Decide({ order, wish, onClose }: Props & { wish: ChangeFacts }) {
  const looked = useQuery({
    queryKey: ['wish', order.id, wish.id, wish.at],
    queryFn: ({ signal }) => post<ChangeView>(`/office/orders/${order.id}/look`, { document: wish.document }, signal),
  })
  const { errors, isBusy, form, note } = useOrderForm(order, `changes/${wish.id}`, (values, _, button) => ({ accept: button === 'yes', answer: read(values, 'answer') }), onClose)
  return (
    <Dialog title="The customer wants another plan" className="dialog-wide" onClose={onClose}>
      <Loaded from={looked}>
        {(view) => {
          const more = Number(view.more)
          return (
            <form {...form} className="form decide">
              {note}
              <div className="old-version">
                <div><PlanDrawing pieces={wish.document.pieces} models={wish.document.models} label={`The wished plan. ${view.words}`} measures /><p className="fine">{view.words}</p></div>
                <div>
                  <h3>{more === 0 ? 'The price stays the same.' : `${dollars(Math.abs(more))} ${more > 0 ? 'more' : 'less'}: ${dollars(view.new_total)}`}</h3>
                  <DifferenceList items={view.items} />
                  {wish.note && <p>“{wish.note}”</p>}
                  {!view.availability.free && <p className="notice notice-act">{view.availability.message}</p>}
                </div>
              </div>
              <Area label="Your answer to the customer" name="answer" errors={errors} maxLength={600} isOptional />
              <div className="dialog-buttons">
                <button className="button button-blue" value="yes" disabled={!view.availability.free || isBusy}>{isBusy ? 'One moment' : 'Accept, and save the new version'}</button>
                <button className="button button-second" value="no" disabled={isBusy}>Say no</button>
              </div>
            </form>
          )
        }}
      </Loaded>
    </Dialog>
  )
}
