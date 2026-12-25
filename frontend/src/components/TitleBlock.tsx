/** The ruled box of an architect's plan. The same cells in the same order as in backend/app/website/templates/parts/title_block.html. */

import type { ReactNode } from 'react'

import { cellDay, dollars } from '@/api/plans'

import { State, type Tone } from './State'

/** The large price: the cents are smaller, like on a price tag. */
export function BigPrice({ amount }: { amount: string | number }) {
  const [whole, cents] = dollars(amount).split('.')
  return <>{whole}<small>.{cents}</small></>
}

interface Props {
  /** "Plan 0626" before the booking, "F-1024" afterwards */
  name?: string
  title: string
  scale: string
  date: string
  /** Instead of the date, for example when nobody has named it yet */
  dateText?: string | undefined
  guests: number
  tent: string
  total: string
  totalName?: string
  second: { name: string; amount: string }
  state: { tone: Tone; text: string }
  /** With this function, the number of guests gets two buttons. */
  onGuests?: (by: number) => void
  children?: ReactNode
}

export function TitleBlock({ name, title, scale, date, dateText, guests, tent, total, totalName = 'Everything, with tax', second, state, onGuests, children }: Props) {
  return (
    <dl className={`title-block${children ? '' : ' without-action'}`}>
      <div className="cell cell-plan"><dt>{name ?? `Plan ${date.slice(5).replace('-', '')}`}</dt><dd>{title}</dd></div>
      <div className="cell cell-scale"><dt>Scale</dt><dd>{scale}</dd></div>
      <div className="cell cell-date"><dt>Date</dt><dd>{dateText ?? cellDay(date)}</dd></div>
      <div className="cell cell-guests">
        <dt>Guests</dt>
        <dd>
          {onGuests && <button type="button" className="step" aria-label="10 guests fewer" onClick={() => onGuests(-10)}>−</button>}
          <span data-field="guests">{guests}</span>
          {onGuests && <button type="button" className="step" aria-label="10 guests more" onClick={() => onGuests(10)}>+</button>}
        </dd>
      </div>
      <div className="cell cell-tent"><dt>Tent</dt><dd>{tent}</dd></div>
      <div className="cell cell-price"><dt>{totalName}</dt><dd data-field="total"><BigPrice amount={total} /></dd></div>
      <div className="cell cell-deposit"><dt>{second.name}</dt><dd>{dollars(second.amount)}</dd></div>
      <div className="cell cell-free"><dt className="hidden">State</dt><dd><State tone={state.tone}>{state.text}</State></dd></div>
      {children && <div className="cell cell-action"><dt className="hidden">Next step</dt><dd>{children}</dd></div>}
    </dl>
  )
}
