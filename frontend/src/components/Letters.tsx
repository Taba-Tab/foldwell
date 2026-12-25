/** Emails exactly as they arrive: a list, and the chosen one as a page or as plain text. */

import { type ReactNode, useState } from 'react'

import { type Letter, momentText } from '@/api/orders'

import { State } from './State'

const STATES: Record<string, ['ok' | 'wait' | 'act', string]> = { sent: ['ok', 'Sent'], waiting: ['wait', 'Waiting'], failed: ['act', 'Not sent'] }

interface Props {
  letters: Letter[]
  /** The address of the emails as pages. They bring their own styles, so they stand in a frame. */
  pages: string
  empty: string
  /** What else can be done with the chosen email */
  children?: (letter: Letter) => ReactNode
}

export function Letters({ letters, pages, empty, children }: Props) {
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
              <span className="numbers">{one.state === 'failed' ? <span className="overdue">Not sent</span> : momentText(one.at)}</span>
            </button>
          </li>
        ))}
      </ul>
      <article aria-label={letter.subject}>
        <header>
          <div>
            <p>To {letter.to_name && `${letter.to_name}, `}{letter.to_address}</p>
            <State tone={tone}>{word}{letter.sent_at ? `, ${momentText(letter.sent_at)}` : ''}</State>
            {children?.(letter)}
          </div>
          {!letter.is_private && (
            <span className="switch" role="group" aria-label="Form of the email">
              <button type="button" aria-pressed={!asText} onClick={() => setAsText(false)}>As a page</button>
              <button type="button" aria-pressed={asText} onClick={() => setAsText(true)}>As text</button>
            </span>
          )}
        </header>
        <Words letter={letter} pages={pages} asText={asText} />
      </article>
    </div>
  )
}

function Words({ letter, pages, asText }: { letter: Letter; pages: string; asText: boolean }) {
  if (letter.is_private) return <p className="private-letter">The link in this email opens an account. So only the person who got it can read it.</p>
  if (asText) return <pre>{letter.text}</pre>
  return <iframe title={letter.subject} src={`${pages}/${letter.id}`} sandbox="allow-top-navigation-by-user-activation allow-popups" />
}
