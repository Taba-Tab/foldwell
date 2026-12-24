/** Messages from customers. The oldest one stands on top, because it has waited the longest. */

import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { post } from '@/api/client'
import type { InboxPage, MessageDetail, MessageFacts } from '@/api/office'
import { momentText } from '@/api/orders'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { Area, read, useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'
import { State, type Tone } from '@/components/State'

import { PageHead, Pages } from './Shell'

const TABS = [['new', 'Waiting'], ['answered', 'Answered'], ['closed', 'Closed']] as const
const LEADS = { new: 'The oldest message comes first.', answered: 'Quotes and replies that went out.', closed: 'Nobody had to answer these.' }

export const messageTone = ({ state }: MessageFacts): Tone => ({ new: 'wait', quoted: 'ok', answered: 'ok', closed: 'off' } as const)[state]
export const senderOf = (message: MessageFacts) => message.name || message.email || message.phone || 'No name'

export function Inbox() {
  const [asked, setAsked] = useSearchParams()
  const tab = TABS.find(([name]) => name === asked.get('tab'))?.[0] ?? 'new'
  const page = Number(asked.get('page') ?? 1)
  const [isPasting, setPasting] = useState(false)
  const found = useRead<InboxPage>(`/office/inbox?tab=${tab}&page=${page}`, { every: 30_000 })
  const count = found.data?.counts
  const lead = tab === 'new' && count?.new === 0 ? 'Every message has an answer.' : LEADS[tab]
  return (
    <>
      <PageHead title="Inbox" lead={lead}><button type="button" className="button button-blue" onClick={() => setPasting(true)}>Paste an email</button></PageHead>
      <div className="filters">
        <div className="chips" role="group" aria-label="Which messages">
          {TABS.map(([name, text]) => <button key={name} type="button" aria-pressed={tab === name} onClick={() => setAsked(name === 'new' ? {} : { tab: name })}>{text}{count && <span className="numbers"> {count[name]}</span>}</button>)}
        </div>
      </div>
      <Loaded from={found}>
        {(answer) => (
          <>
            {answer.messages.length > 0 ? <Messages messages={answer.messages} /> : <p className="empty">{tab === 'new' ? 'No message waits. New ones appear here by themselves.' : 'Nothing here yet.'}</p>}
            <Pages page={answer.page} pages={answer.pages} onPage={(next) => setAsked({ tab, page: String(next) })} />
          </>
        )}
      </Loaded>
      {isPasting && <PasteDialog onClose={() => setPasting(false)} />}
    </>
  )
}

function Messages({ messages }: { messages: InboxPage['messages'] }) {
  return (
    <ul className="inbox-list">
      {messages.map((message) => (
        <li key={message.id}>
          <p className="numbers">{momentText(message.received_at)}</p>
          <div>
            <h2><Link to={`/office/inbox/${message.id}`}>{message.title}</Link></h2>
            <p className="letter-from">{senderOf(message)}{message.language === 'es' && ', in Spanish'}</p>
            <p className="letter-start" lang={message.language}>{message.start}</p>
          </div>
          <div>
            <State tone={messageTone(message)}>{message.state_words}</State>
            <p className="letter-summary">{message.draft_state === 'waiting' ? 'Being read right now' : message.summary || 'No facts found'}</p>
            {message.answered_by && <p className="fine">{message.answered_by}, {momentText(message.answered_at!)}</p>}
          </div>
        </li>
      ))}
    </ul>
  )
}

function PasteDialog({ onClose }: { onClose: () => void }) {
  const go = useNavigate()
  const saving = useSend((text: string) => post<MessageDetail>('/office/inbox', { text }), (message) => { void go(`/office/inbox/${message.id}`) })
  const { form, errors, problem, isBusy } = useForm(async (values) => { await saving.mutateAsync(read(values, 'text')) })
  return (
    <Dialog title="Paste an email" onClose={onClose}>
      <form className="form" {...form}>
        {problem && <ProblemNote problem={problem} />}
        <Area label="The whole email" name="text" errors={errors} required minLength={5} maxLength={10_000} rows={11} help="With or without the lines From and Subject. Names, addresses and phone numbers stay here: they are taken out before an outside assistant reads anything." />
        <div className="dialog-buttons"><button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : 'Read this message'}</button></div>
      </form>
    </Dialog>
  )
}
