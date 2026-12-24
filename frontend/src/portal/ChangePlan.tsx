/** A wish for another plan. The customer uses the same planner, but with the prices of their own order. */

import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { post } from '@/api/client'
import type { PortalEvent } from '@/api/orders'
import { longDay } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { ProblemNote, problemOf } from '@/components/Notice'
import type { PlanDocument } from '@/plan/types'
import { OrderBench } from '@/planner/OrderBench'

export default function ChangePlan() {
  const { id = '' } = useParams()
  const event = useRead<PortalEvent>(`/portal/events/${id}`)
  return <Loaded from={event}>{(facts) => <Wish event={facts} />}</Loaded>
}

function Wish({ event }: { event: PortalEvent }) {
  const go = useNavigate()
  const path = `/portal/events/${event.id}`
  const [note, setNote] = useState('')
  const open = event.changes[0]?.state === 'open' ? event.changes[0] : null
  const sending = useSend((document: PlanDocument) => post(`${path}/changes`, { document, note }), () => go(path))
  return (
    <OrderBench
      order={event} look={`${path}/look`} start={open?.document ?? event.plan.document} title={`Your wish for ${longDay(event.event_date)}`} back={path}
      button="Send my wish" isBusy={sending.isPending} onSend={sending.mutate}
      messages={sending.error && <ProblemNote problem={problemOf(sending.error)} />}
      fields={<label className="field"><span>A sentence for us, if you like</span><textarea value={note} maxLength={600} onChange={(change) => setNote(change.target.value)} /></label>}
    />
  )
}
