/** The title block of an order, with its number instead of the plan's. */

import type { ReactNode } from 'react'

import type { OrderFacts, PlanFacts } from '@/api/orders'

import { orderTone } from './State'
import { TitleBlock } from './TitleBlock'

interface Props { order: OrderFacts; plan: PlanFacts; second: { name: string; amount: string }; state?: { tone: 'ok' | 'wait' | 'act' | 'off'; text: string }; children?: ReactNode }

export const OrderBlock = ({ order, plan, second, state, children }: Props) => (
  <TitleBlock
    name={`Order F-${order.number}`} title={order.title} scale={plan.scale} date={order.event_date} guests={order.guests} tent={plan.tent} total={plan.total}
    second={second} state={state ?? { tone: orderTone(order.state, order.needs_person), text: order.state_words }}
  >
    {children}
  </TitleBlock>
)
