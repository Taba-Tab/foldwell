/** Signing in without a password: a link by email, good for one use. */

import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import { post } from '@/api/client'
import type { Session } from '@/api/orders'
import { useSend } from '@/components/data'
import { Input, read, useForm } from '@/components/Fields'
import { ProblemNote, problemOf } from '@/components/Notice'

export function SignIn({ isDemo }: { isDemo: boolean }) {
  const [sent, setSent] = useState('')
  const [address, setAddress] = useState('')
  const { errors, problem, isBusy, form } = useForm(async (values) => {
    setSent((await post<{ message: string }>('/portal/link', { email: read(values, 'email') })).message)
  })
  return (
    <div className="paper-page narrow-page">
      <header className="page-head">
        <h1>See your event.</h1>
        <p className="lead">There is no password. We send you a link that works once and for 15 minutes.</p>
      </header>
      <form {...form} className="form">
        {problem && !problem.fields.email && <ProblemNote problem={problem} />}
        <Input label="Your email" name="email" type="email" errors={errors} required autoComplete="email" value={address} onChange={(event) => setAddress(event.target.value)} />
        <button className="button" disabled={isBusy}>{isBusy ? 'Sending' : 'Send me the link'}</button>
        <div role="status">{sent && <p className="notice notice-ok">{sent}</p>}</div>
        {isDemo && (
          <div className="demo-help">
            <h2>This is a demo</h2>
            <p>No real email leaves this page. It lands in <Link to="/mailbox">your demo mailbox</Link>, and the link in it really works.</p>
            <p>Use the address of your own booking, or try <button type="button" className="text-button" onClick={() => setAddress(EXAMPLE)}>{EXAMPLE}</button>.</p>
          </div>
        )}
      </form>
    </div>
  )
}

/** A customer of the demo company with a booked event */
const EXAMPLE = 'ana.solis@example.com'

/** Behind the link of the email. Only the button uses the link up, so mail scanners that open every link do no harm. */
export function OpenLink() {
  const token = location.hash.slice(1)
  const check = useQuery({ queryKey: ['link', token], queryFn: () => post<{ works: boolean }>('/portal/link/check', { token }), enabled: token.length > 19, staleTime: Infinity, retry: 1 })
  const open = useSend(() => post<Session>('/portal/session', { token }), () => location.replace('/portal'))
  const isOver = token.length < 20 || check.data?.works === false || open.error
  return (
    <div className="paper-page narrow-page">
      <header className="page-head">
        <h1>{isOver ? 'This link is over.' : 'Welcome back.'}</h1>
        <p className="lead">{isOver ? 'It works once and for 15 minutes. A new one takes a few seconds.' : 'One click, and you see your events.'}</p>
      </header>
      <div className="form">
        {check.error && <ProblemNote problem={problemOf(check.error)} />}
        {isOver
          ? <p><Link className="button" to="/portal">Send me a new link</Link></p>
          : <p><button type="button" className="button" disabled={open.isPending || check.isPending} onClick={() => open.mutate(undefined)}>Open my events</button></p>}
      </div>
    </div>
  )
}
