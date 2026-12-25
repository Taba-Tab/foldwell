/** Every email of the company: whether it has left, and exactly how it looks. */

import { Link } from 'react-router'

import { post } from '@/api/client'
import type { OutboxPage } from '@/api/company'
import { Letters } from '@/components/Letters'
import { Loaded, useRead, useSend } from '@/components/data'

import { PageHead, Pages } from './Shell'
import { Chips, NothingFits, Picker, SearchField, useFilters } from './filters'

const STATES = [['', 'All'], ['sent', 'Sent'], ['waiting', 'Waiting'], ['failed', 'Not sent']] as const

export function Outbox() {
  const { values: { text, kind, state }, query, ask, clear } = useFilters('text', 'kind', 'state')
  const found = useRead<OutboxPage>(`/office/outbox?${query}`, { keeps: true, every: 15_000 })
  const sending = useSend((id: number) => post(`/office/outbox/${id}/send`))
  const isEverything = !text && !kind && !state
  return (
    <>
      <PageHead title="Emails" lead={found.data && (found.data.really_sends ? 'Every email exactly as it arrives.' : 'Every email exactly as it would arrive. This demo sends none of them.')} />
      <div className="filters">
        <SearchField label="Search emails" placeholder="Name, address or subject" value={text} onSearch={(next) => ask({ text: next })} />
        <Picker label="Kind" value={kind} options={[['', 'All kinds'], ...(found.data?.kinds ?? [])]} onChoose={(next) => ask({ kind: next })} />
        <Chips label="State" value={state} options={STATES} onChoose={(next) => ask({ state: next })} />
      </div>
      <Loaded from={found}>
        {({ letters, page, pages }) => (
          <>
            {letters.length === 0 && (isEverything ? <p className="empty">No email yet. The first one leaves with the first quote or booking.</p> : <NothingFits onClear={clear}>No email fits.</NothingFits>)}
            {letters.length > 0 && (
              <Letters letters={letters} pages="/api/office/outbox" empty="">
                {(letter) => (
                  <>
                    {letter.order_id && <Link to={`/office/orders/${letter.order_id}`}>Open the order</Link>}
                    {letter.state === 'failed' && <button type="button" className="small-button is-main" disabled={sending.isPending} onClick={() => sending.mutate(letter.id)}>Send it again</button>}
                  </>
                )}
              </Letters>
            )}
            <Pages page={page} pages={pages} onPage={(next) => ask({ page: String(next) })} />
          </>
        )}
      </Loaded>
    </>
  )
}
