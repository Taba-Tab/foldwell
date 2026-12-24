/** The outbox: every email exactly as it would arrive. The demo sends none of them. */

import { useState } from 'react'

import { type Letter, momentText } from '@/api/orders'

import { State } from './State'

const STATES: Record<string, ['ok' | 'wait' | 'act', string]> = { sent: ['ok', 'Sent'], waiting: ['wait', 'Waiting'], failed: ['act', 'Not sent'] }

/** `pages` is the address of the emails as pages. They bring their own styles, so they stand in a frame. */
export function Letters({ letters, pages, empty }: { letters: Letter[]; pages: string; empty: string }) {
  const [chosen, setChosen] = useState<number | null>(null)
  const [asText, setAsText] = useState(false)
  const letter = letters.find((one) => one.id === chosen) ?? letters[0]
  if (!letter) return <p className="empty">{empty}</p>
  const [tone, word] = STATES[letter.state] ?? ['wait', letter.state]
  return (
    <div className="letters">
      <ul>
        {letters.map((one) => (
          <li key={one.id}>
            <button type="button" aria-current={one.id === letter.id} onClick={() => setChosen(one.id)}>
              <b>{one.subject}</b>
              <span>{one.to_name || one.to_address}</span>
              <span className="numbers">{momentText(one.at)}</span>
            </button>
          </li>
        ))}
      </ul>
      <article>
        <header>
          <p>To {letter.to_name && `${letter.to_name}, `}{letter.to_address}</p>
          <State tone={tone}>{word}{letter.sent_at ? `, ${momentText(letter.sent_at)}` : ''}</State>
          <span className="switch" role="group" aria-label="Form of the email">
            <button type="button" aria-pressed={!asText} onClick={() => setAsText(false)}>As a page</button>
            <button type="button" aria-pressed={asText} onClick={() => setAsText(true)}>As text</button>
          </span>
        </header>
        {asText
          ? <pre>{letter.text}</pre>
          : <iframe title={letter.subject} src={`${pages}/${letter.id}`} sandbox="allow-top-navigation-by-user-activation allow-popups" />}
      </article>
    </div>
  )
}
