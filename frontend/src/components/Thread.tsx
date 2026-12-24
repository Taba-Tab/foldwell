/** One simple conversation between customer and office */

import { type FormEvent, useState } from 'react'

import { type Message, momentText } from '@/api/orders'

import { ProblemNote, problemOf } from './Notice'

interface Props { messages: Message[]; me: 'customer' | 'office'; other: string; onSend: (text: string) => Promise<unknown> }

export function Thread({ messages, me, other, onSend }: Props) {
  const [text, setText] = useState('')
  const [isBusy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  async function send(event: FormEvent): Promise<void> {
    event.preventDefault()
    if (!text.trim() || isBusy) return
    setBusy(true)
    setError(null)
    try {
      await onSend(text.trim())
      setText('')
    } catch (problem) {
      setError(problem)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="thread">
      {messages.length === 0 && <p className="empty">No messages yet.</p>}
      <ol>
        {messages.map((message) => (
          <li key={message.id} className={message.author === me ? 'is-mine' : ''}>
            <p className="fine">{message.author === me ? 'You' : other}, {momentText(message.at)}</p>
            <p className="words">{message.text}</p>
          </li>
        ))}
      </ol>
      {error !== null && <ProblemNote problem={problemOf(error)} />}
      <form onSubmit={(event) => void send(event)}>
        <label className="field"><span className="hidden">Your message</span><textarea value={text} maxLength={2000} placeholder={me === 'customer' ? 'Write to us' : 'Write to the customer'} onChange={(event) => setText(event.target.value)} /></label>
        <button className="small-button" disabled={!text.trim() || isBusy}>{isBusy ? 'Sending' : 'Send'}</button>
      </form>
    </div>
  )
}
