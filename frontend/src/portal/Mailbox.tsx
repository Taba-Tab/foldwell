/** Only in the demo: what would be in the mailbox of the customer. */

import type { Letter } from '@/api/orders'
import { Loaded, useRead } from '@/components/data'
import { Letters } from '@/components/Letters'

export function Mailbox() {
  const letters = useRead<Letter[]>('/demo/letters', { every: 4000 })
  return (
    <div className="paper-page">
      <header className="page-head">
        <h1>Your demo mailbox</h1>
        <p className="lead">Every email that this demo has written to you since your first click. None of them has left this page.</p>
      </header>
      <Loaded from={letters}>{(all) => <Letters letters={all} pages="/api/demo/letters" empty="Nothing yet. Book a plan or ask for a sign-in link, and the email lands here within seconds." />}</Loaded>
    </div>
  )
}
