/** What all parts of the order page share: sending a change, and what happens when somebody else was faster. */

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useRef } from 'react'

import { type Problem, post } from '@/api/client'
import type { OfficeOrder, UsedBy } from '@/api/office'
import { momentText } from '@/api/orders'
import { monthDay } from '@/api/plans'
import { useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'

export interface Sent { path: string; body?: unknown }

/** Every change answers with the whole order, so the page shows the new state at once. */
export function useOrderAct(id: number) {
  const queries = useQueryClient()
  const key = `/office/orders/${id}`
  return useMutation({
    mutationFn: ({ path, body }: Sent) => post<OfficeOrder>(`${key}/${path}`, body ?? {}),
    onSuccess: async (order) => {
      if (order.plan) queries.setQueryData([key], order)
      await queries.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] !== key })
    },
  })
}
export type OrderAct = ReturnType<typeof useOrderAct>

interface News { actor: string; action: string; old: string; new: string; at: string }

/** Two people had the same order open. The second one sees what is new and decides. Nothing is overwritten silently. */
export function Conflict({ problem, onAnyway }: { problem: Problem; onAnyway: () => void }) {
  const news = (problem.news as News[] | undefined) ?? []
  return (
    <div className="notice notice-act" role="alert">
      <p>{problem.message}</p>
      <ul className="news">
        {news.slice(0, 3).map((one) => <li key={one.at + one.action}><b>{one.actor}</b>, {momentText(one.at)}: {one.action}{one.new && `, ${one.new}`}</li>)}
      </ul>
      <p><button className="text-button" onClick={onAnyway}>Save mine anyway</button></p>
    </div>
  )
}

/** A form of an order. It remembers which state of the order was on the screen when it was opened, and `body` gets this number. */
export function useOrderForm(order: OfficeOrder, path: string, body: (values: FormData, revision: number, button: string) => object, onDone: () => void) {
  const seen = useRef(order.revision)
  const act = useOrderAct(order.id)
  const form = useForm(async (values, button) => {
    await act.mutateAsync({ path, body: body(values, seen.current, button) })
    onDone()
  })
  const { problem } = form
  const note = !problem ? null : problem.code === 'changed_meanwhile'
    ? <Conflict problem={problem} onAnyway={() => { seen.current = problem.revision as number }} />
    : <ProblemNote problem={problem} />
  return { ...form, note }
}

/** A change would take something from orders. The office decides before anything is saved. */
export function Losing({ problem, isBusy, onDecide }: { problem: Problem; isBusy: boolean; onDecide: (decision: 'partner' | 'later') => void }): ReactNode {
  const orders = (problem.orders as UsedBy[] | undefined) ?? []
  return (
    <div className="notice notice-act" role="alert">
      <p><b>{problem.message}</b></p>
      <ul className="news">{orders.map((order) => <li key={order.id}><a href={`/office/orders/${order.id}`}>F-{order.number}, {order.title}</a>, {monthDay(order.event_date)}, uses {order.pieces}</li>)}</ul>
      <p className="dialog-buttons">
        <button type="button" className="small-button" disabled={isBusy} onClick={() => onDecide('partner')}>Rent the missing ones from a partner</button>
        <button type="button" className="small-button" disabled={isBusy} onClick={() => onDecide('later')}>Save it, I decide later</button>
      </p>
    </div>
  )
}
