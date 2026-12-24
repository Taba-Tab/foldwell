/** The door of the office: email and password. In the demo two buttons open it without them. */

import { useState } from 'react'

import { post } from '@/api/client'
import { Input, read, useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'
import { goAs } from '@/site/frame'

export function SignIn({ isDemo, signedInAs }: { isDemo: boolean; signedInAs: string }) {
  const { errors, problem, isBusy, form } = useForm(async (values) => {
    await post('/session/login', { email: read(values, 'email'), password: read(values, 'password') })
    location.reload()
  })
  return (
    <div className="paper-page narrow-page">
      <header className="page-head">
        <h1>The office</h1>
        <p className="lead">{signedInAs ? `You are signed in as ${signedInAs}, and this door is for the office.` : 'For the people who answer the phone, load the trucks and send the invoices.'}</p>
      </header>
      {isDemo && (
        <div className="demo-help">
          <h2>This is a demo</h2>
          <p>Everybody in it is invented, so you do not need a password.</p>
          <p className="dialog-buttons">
            <button type="button" className="button button-blue" onClick={() => void goAs('office', location.pathname + location.search)}>Open as the office</button>
            <button type="button" className="button button-second" onClick={() => void goAs('owner', location.pathname + location.search)}>Open as the owner</button>
          </p>
        </div>
      )}
      <form {...form} className="form">
        {problem && <ProblemNote problem={problem} />}
        <Input label="Email" name="email" type="email" errors={errors} required autoComplete="username" />
        <Input label="Password" name="password" type="password" errors={errors} required autoComplete="current-password" />
        <button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : 'Sign in'}</button>
      </form>
    </div>
  )
}

/** The page behind the invitation for a new team member. The secret stands behind the #, where no server ever sees it. */
export function Invitation() {
  const [token] = useState(() => location.hash.slice(1))
  const { errors, problem, isBusy, form } = useForm(async (values) => {
    await post('/session/invitation', { token, password: read(values, 'password') })
    location.assign('/office')
  })
  return (
    <div className="paper-page narrow-page">
      <header className="page-head"><h1>Welcome to the team.</h1><p className="lead">Choose a password, and you can start.</p></header>
      <form {...form} className="form">
        {problem && <ProblemNote problem={problem} />}
        <Input label="Your new password" name="password" type="password" errors={errors} required minLength={12} data-wrong="At least 12 characters. A short sentence is easy to remember." autoComplete="new-password" help="At least 12 characters. A short sentence is easy to remember." />
        <button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : 'Save and open the office'}</button>
      </form>
    </div>
  )
}
