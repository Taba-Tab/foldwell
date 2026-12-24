/** Another plan for an order. First the difference in items, stock and price, then a new version. The old one stays readable. */

import { useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import type { OfficeOrder } from '@/api/office'
import { Loaded, useRead } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'
import type { PlanDocument } from '@/plan/types'
import { OrderBench } from '@/planner/OrderBench'

import { PageHead } from './Shell'
import { Conflict, useOrderAct } from './order'

export default function ChangeOrder() {
  const { id = '' } = useParams()
  const found = useRead<OfficeOrder>(`/office/orders/${id}`)
  return <Loaded from={found}>{(order) => (order.can_change ? <Change key={order.id} order={order} /> : <PageHead title={`F-${order.number} cannot change any more`} lead={`This order is ${order.state_words.toLowerCase()}. For a problem on the road, call the crew.`} />)}</Loaded>
}

function Change({ order }: { order: OfficeOrder }) {
  const go = useNavigate()
  const act = useOrderAct(order.id)
  // The number of the order when this page was opened. If somebody else saves in the meantime, the server notices it.
  const seen = useRef(order.revision)
  const [reason, setReason] = useState('')
  const [discount, setDiscount] = useState(String(Number(order.discount.percent)))
  const [why, setWhy] = useState(order.discount.reason)
  const percent = Math.min(100, Math.max(0, Number(discount) || 0))
  const isNewDiscount = percent !== Number(order.discount.percent)
  const extra = useMemo(() => ({ discount: percent }), [percent])
  const problem = act.error ? problemOf(act.error) : null
  const send = (document: PlanDocument) => act.mutate(
    { path: 'plan', body: { document, reason: reason.trim() || (isNewDiscount ? 'Another discount' : 'Changed by the office'), discount: percent, discount_reason: why.trim(), revision: seen.current } },
    { onSuccess: () => { void go(`/office/orders/${order.id}`) } },
  )
  return (
    <OrderBench
      order={order} look={`/office/orders/${order.id}/look`} extra={extra} start={order.plan.document} title={`Another plan for F-${order.number}`} back={`/office/orders/${order.id}`}
      button={order.state === 'quote' ? 'Save this version' : `Save as version ${order.version + 1}`} hasMore={isNewDiscount} isBusy={act.isPending} onSend={send}
      messages={problem && (problem.code === 'changed_meanwhile' ? <Conflict problem={problem} onAnyway={() => { seen.current = problem.revision as number; act.reset() }} /> : <ProblemNote problem={problem} />)}
      fields={(
        <>
          <label className="field"><span>Why does the plan change?</span><input value={reason} maxLength={300} placeholder="20 guests more" onChange={(event) => setReason(event.target.value)} /></label>
          <div className="two-fields narrow-first">
            <label className="field"><span>Discount in %</span><input type="number" min="0" max={order.most_discount} step="0.5" value={discount} onChange={(event) => setDiscount(event.target.value)} /></label>
            {percent > 0 && <label className="field"><span>Reason of the discount</span><input value={why} maxLength={300} onChange={(event) => setWhy(event.target.value)} /></label>}
          </div>
        </>
      )}
    />
  )
}
