/** Before the first list: sign in, or say honestly that this phone has nothing stored yet. */

import { post } from '@/api/client'
import { Input, read, useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'
import { goAs } from '@/site/frame'

import { phone, usePhone } from './phone'

export function SignIn() {
  const { status, demo, signedInAs, line } = usePhone()
  const { errors, problem, isBusy, form } = useForm(async (values) => {
    await post('/session/login', { email: read(values, 'email'), password: read(values, 'password') })
    location.reload()
  })
  if (status === 'starting') return <main className="crew-main"><p className="app-wait" role="status">One moment.</p></main>
  if (status === 'empty') {
    return (
      <main className="crew-main crew-door">
        <h1>No signal, and no list yet.</h1>
        <p>This phone has nothing stored. Open this page once with a signal, and it works without one from then on.</p>
        <button type="button" className="crew-button is-main" onClick={() => void phone.talk()}>Try again</button>
      </main>
    )
  }
  const waiting = line.filter((report) => report.outcome === 'waiting').length
  return (
    <main className="crew-main crew-door">
      <h1>The crew</h1>
      <p>{signedInAs ? `You are signed in as ${signedInAs}. This door is for the people on the trucks.` : 'For the people on the trucks.'}</p>
      {waiting > 0 && <p className="notice">{waiting === 1 ? 'One report is' : `${waiting} reports are`} still on this phone. Sign in, and it goes to the office.</p>}
      {demo && <div className="crew-section"><p>This is a demo, and everybody in it is invented. You do not need a password.</p><button type="button" className="crew-button is-main" onClick={() => void goAs('crew')}>Open as the crew</button></div>}
      <form {...form} className="form">
        {problem && <ProblemNote problem={problem} />}
        <Input label="Email" name="email" type="email" errors={errors} required autoComplete="username" />
        <Input label="Password" name="password" type="password" errors={errors} required autoComplete="current-password" />
        <button className="crew-button is-main" disabled={isBusy}>{isBusy ? 'One moment' : 'Sign in'}</button>
      </form>
    </main>
  )
}
