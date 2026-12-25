/** Who works here and what everybody may do. New people come in by an invitation and choose their own password. */

import { useState } from 'react'

import { post, put } from '@/api/client'
import type { TeamMember, TeamPage } from '@/api/company'
import { Dialog } from '@/components/Dialog'
import { Input, Select, read, useForm } from '@/components/Fields'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State } from '@/components/State'
import { Loaded, useRead, useSend } from '@/components/data'
import './settings.css'

import { PageHead } from './Shell'
import { HistoryList } from './history'

const ROLES: [string, string][] = [['crew', 'Crew'], ['office', 'Office'], ['owner', 'Owner']]
const RIGHTS = [
  ['Crew', 'Own stops on the phone: load list, set-up plan, photos and signature. No prices.'],
  ['Office', 'Messages, quotes, orders, stock and trucks.'],
  ['Owner', 'Everything, also prices, website, reports, settings and the team.'],
] as const
const STATES = { active: ['ok', 'In the team'], waiting: ['wait', 'Invited, not signed in yet'], left: ['off', 'Not in the team any more'] } as const

export function Team() {
  const found = useRead<TeamPage>('/office/team')
  const [open, setOpen] = useState<TeamMember | 'new' | null>(null)
  const [said, setSaid] = useState('')
  const sending = useSend(({ id }: TeamMember) => post(`/office/team/${id}/link`, {}), (_, { email }) => setSaid(`A new link is on its way to ${email}. Older links stop working.`))
  return (
    <>
      <PageHead title="Team" lead="Everybody has their own sign-in, so the activity shows who did what."><button type="button" className="small-button is-main" onClick={() => setOpen('new')}>Invite somebody</button></PageHead>
      <Loaded from={found}>
        {({ people, history, has_mailbox }) => (
          <>
            <div role="status">{said && <p className="notice notice-ok">{said} {has_mailbox && <a href="/mailbox">Open the demo mailbox</a>}</p>}</div>
            {sending.error && <ProblemNote problem={problemOf(sending.error)} />}
            <table className="list-table team-table">
              <thead><tr><th scope="col">Name</th><th scope="col">Phone</th><th scope="col">Role</th><th scope="col">State</th><td /></tr></thead>
              <tbody>
                {people.map((member) => (
                  <tr key={member.id} className={member.state === 'left' ? 'is-off' : ''}>
                    <th scope="row">{member.name}{member.is_me && ' (you)'}<span>{member.email}</span></th>
                    <td data-name="Phone" className="numbers">{member.phone}</td>
                    <td data-name="Role">{member.role_name}</td>
                    <td data-name="State"><State tone={STATES[member.state][0]}>{STATES[member.state][1]}</State></td>
                    <td><div className="team-work">
                      {member.state !== 'left' && <button type="button" className="text-button" disabled={sending.isPending} onClick={() => sending.mutate(member)}>{member.state === 'waiting' ? 'Send again' : 'New password'}<span className="hidden"> for {member.name}</span></button>}
                      <button type="button" className="text-button" onClick={() => setOpen(member)}>Change<span className="hidden"> {member.name}</span></button>
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <section className="settings-history" aria-labelledby="rights"><h2 id="rights">Who may do what</h2><dl className="plain-facts">{RIGHTS.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl></section>
            {history.length > 0 && <section className="settings-history" aria-labelledby="changes"><h2 id="changes">Last changes</h2><HistoryList lines={history} /></section>}
          </>
        )}
      </Loaded>
      {open && <MemberDialog member={open === 'new' ? null : open} onClose={() => setOpen(null)} onSaid={setSaid} />}
    </>
  )
}

function MemberDialog({ member, onClose, onSaid }: { member: TeamMember | null; onClose: () => void; onSaid: (text: string) => void }) {
  const saving = useSend((body: object) => (member ? put(`/office/team/${member.id}`, body) : post('/office/team', body)), onClose)
  const { form, errors, problem, isBusy } = useForm(async (values, button) => {
    const facts = { name: read(values, 'name'), phone: read(values, 'phone'), role: member?.is_me ? member.role : read(values, 'role') }
    if (!member) {
      await saving.mutateAsync({ ...facts, email: read(values, 'email') })
      onSaid(`The invitation is on its way to ${read(values, 'email')}. The link works for 7 days.`)
      return
    }
    const isIn = member.state !== 'left'
    await saving.mutateAsync({ ...facts, is_active: button === 'switch' ? !isIn : isIn })
    onSaid(button === 'switch' ? (isIn ? `${member.name} is signed out everywhere.` : `${member.name} is back in the team.`) : 'Saved.')
  })
  const first = member?.name.split(' ')[0]
  return (
    <Dialog title={member ? member.name : 'Invite somebody'} onClose={onClose}>
      <form className="form" {...form}>
        {problem && <ProblemNote problem={problem} />}
        <Input label="Name" name="name" errors={errors} defaultValue={member?.name} required minLength={2} maxLength={120} />
        {!member && <Input label="Email" name="email" type="email" errors={errors} required maxLength={200} help="The invitation goes to this address." />}
        <div className="two-fields">
          <Input label="Phone" name="phone" type="tel" errors={errors} defaultValue={member?.phone} isOptional maxLength={40} />
          {member?.is_me ? <Input label="Role" name="role" errors={errors} value={member.role_name} readOnly help="Another owner can change this." /> : <Select label="Role" name="role" errors={errors} options={ROLES} defaultValue={member?.role ?? 'crew'} />}
        </div>
        {member && member.days > 0 && <p className="fine">{first} is planned on a truck on {member.days === 1 ? 'one coming day' : `${member.days} coming days`}. After leaving the crew, these trucks need somebody else.</p>}
        <div className="dialog-buttons">
          <button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : member ? 'Save' : 'Send the invitation'}</button>
          {member && !member.is_me && <button className="text-button" value="switch" disabled={isBusy}>{member.state === 'left' ? 'Back into the team' : 'Take out of the team'}</button>}
        </div>
      </form>
    </Dialog>
  )
}
