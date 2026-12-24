/** The quote for a message: the drawing, the sender and the prepared words are already there. */

import { Link, useParams } from 'react-router'

import type { MessageDetail } from '@/api/office'
import { Loaded, useRead } from '@/components/data'

import { QuoteBench } from './NewQuote'
import { PageHead } from './Shell'

export default function QuoteFromMessage() {
  const { id } = useParams()
  const found = useRead<MessageDetail>(`/office/inbox/${id}`)
  return (
    <Loaded from={found}>
      {({ id: inquiry, name, email, phone, event, draft, no_event }) => (event ? (
        <QuoteBench start={{ inquiry, name, email, phone, document: event.look.document, reply: draft?.quote_words ?? '' }} />
      ) : <PageHead title="Nothing to draw here." lead={<>{no_event || 'This message has its answer already.'} <Link to={`/office/inbox/${id}`}>Back to the message</Link></>} />)}
    </Loaded>
  )
}
