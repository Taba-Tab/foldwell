/** The assistant from the owner's side: what the guide could not answer, what somebody had to correct, and what it has cost. */

import { useState } from 'react'
import { Link } from 'react-router'

import { post } from '@/api/client'
import type { AssistantPage, GuidePage, OpenQuestion, OpenQuestions, Taught } from '@/api/company'
import { momentText } from '@/api/orders'
import { dollars } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { Input, Select, read, useForm } from '@/components/Fields'
import { Meter } from '@/components/Meter'
import { ProblemNote } from '@/components/Notice'

import { PageHead, Pages } from './Shell'

export function Assistant() {
  const found = useRead<AssistantPage>('/office/assistant')
  return (
    <>
      <PageHead title="Assistant" lead="It reads messages and answers questions from your guide. It never names a price, and it never sends anything without a person." />
      <Loaded from={found}>
        {(page) => (
          <div className="item-page">
            <div className="customer-work">
              <Questions />
              <Corrections corrections={page.corrections} />
            </div>
            <aside>
              <Month {...page} />
              {page.readers.length > 0 && <Readers readers={page.readers} />}
            </aside>
          </div>
        )}
      </Loaded>
    </>
  )
}

// ---------------------------------------------------------------- questions without an answer

function Questions() {
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<OpenQuestion | null>(null)
  const [said, setSaid] = useState('')
  const found = useRead<OpenQuestions>(`/office/assistant/questions?page=${page}`, { keeps: true })
  const putting = useSend((id: number) => post(`/office/assistant/questions/${id}/put-away`), () => setSaid('Put away.'))
  return (
    <section aria-labelledby="questions">
      <h2 id="questions">Questions the guide could not answer</h2>
      <p className="notice notice-ok" role="status" hidden={!said}>{said}</p>
      <Loaded from={found}>
        {({ questions, pages }) => (
          <>
            {questions.length === 0 ? <p className="empty">None at the moment. New ones appear here by themselves.</p> : (
              <ul className="question-list">
                {questions.map((question) => (
                  <li key={question.id}>
                    <p className="numbers">{momentText(question.at)}</p>
                    <div>
                      <h3>{question.text}</h3>
                      {question.shown.length > 0 && <p className="fine">The page showed “{question.shown[0]}”, and the visitor asked a person all the same.</p>}
                      {question.inquiry && <p className="fine"><Link to={`/office/inbox/${question.inquiry}`}>It is in the inbox too</Link></p>}
                      <div className="dialog-buttons">
                        <button type="button" className="small-button is-main" onClick={() => setOpen(question)}>Teach the guide<span className="hidden"> {question.text}</span></button>
                        <Link className="small-button" to="/office/guide/new" state={{ question }}>Write an article</Link>
                        <button type="button" className="text-button" disabled={putting.isPending} onClick={() => putting.mutate(question.id)}>Put away<span className="hidden"> {question.text}</span></button>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <Pages page={page} pages={pages} onPage={setPage} />
          </>
        )}
      </Loaded>
      {open && <Teach question={open} onClose={() => setOpen(null)} onDone={(words) => { setOpen(null); setSaid(words) }} />}
    </section>
  )
}

/** An article learns the words of a question. The answer says honestly whether the question finds it now. */
function Teach({ question, onClose, onDone }: { question: OpenQuestion; onClose: () => void; onDone: (words: string) => void }) {
  const guide = useRead<GuidePage>('/office/guide')
  const [isStillLost, setStillLost] = useState(false)
  const teaching = useSend((body: object) => post<Taught>(`/office/assistant/questions/${question.id}/teach`, body))
  const { form, errors, problem, isBusy } = useForm(async (values) => {
    const { finds, is_settled } = await teaching.mutateAsync({ article: Number(read(values, 'article')), other_words: read(values, 'other_words') })
    if (is_settled) onDone(finds.length ? `The question leads to “${finds[0]}” now.` : 'The article has learned the words.')
    setStillLost(!is_settled)
  })
  return (
    <Dialog title="Teach the guide" onClose={onClose}>
      <blockquote className="asked">{question.text}</blockquote>
      <Loaded from={guide}>
        {({ topics }) => (
          <form className="form" {...form}>
            {problem && <ProblemNote problem={problem} />}
            {isStillLost && <p className="notice notice-act" role="alert">The question still finds nothing. Please add more of its words.</p>}
            <Select
              label="Which article answers it?" name="article" errors={errors} required defaultValue="" data-missing="Please choose one, or write a new article."
              options={[['', 'Please choose'], ...topics.flatMap(({ articles }) => articles.map(({ id, title }) => [String(id), title] as const))]}
            />
            <Input label="Words that lead to it from now on" name="other_words" errors={errors} defaultValue={question.words} maxLength={300} help="Leave out what belongs to this one customer only, for example names." />
            <div className="dialog-buttons">
              <button className="button button-blue" disabled={isBusy}>Teach it</button>
              <button type="button" className="text-button" onClick={onClose}>Not now</button>
            </div>
          </form>
        )}
      </Loaded>
    </Dialog>
  )
}

// ---------------------------------------------------------------- corrections

function Corrections({ corrections }: Pick<AssistantPage, 'corrections'>) {
  return (
    <section aria-labelledby="corrections">
      <h2 id="corrections">Values that somebody corrected</h2>
      {corrections.length === 0 ? <p className="empty">Nobody had to correct anything yet.</p> : (
        <table className="list-table correction-table">
          <thead><tr><th scope="col">Message</th><th scope="col">Value</th><th scope="col">Read as</th><th scope="col">Correct</th></tr></thead>
          <tbody>
            {corrections.map((line) => (
              <tr key={`${line.inquiry}${line.field}`}>
                <th scope="row"><Link to={`/office/inbox/${line.inquiry}`}>{line.title}</Link><span>{momentText(line.at)}</span></th>
                <td data-name="Value">{line.field}</td>
                <td data-name="Read">{line.read || 'Not found'}</td>
                <td data-name="Correct"><b>{line.right || 'Not in the message'}</b></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

const Readers = ({ readers }: Pick<AssistantPage, 'readers'>) => (
  <section>
    <h2>How well messages are read</h2>
    {readers.map((reader) => (
      <dl key={reader.label} className="plain-facts">
        <div><dt>Who read</dt><dd>{reader.label}</dd></div>
        <div><dt>Messages</dt><dd>{reader.messages}</dd></div>
        <div><dt>Values found</dt><dd>{reader.values}</dd></div>
        <div><dt>Corrected</dt><dd>{reader.wrong}</dd></div>
        <div><dt>Missed</dt><dd>{reader.missed}</dd></div>
      </dl>
    ))}
  </section>
)

// ---------------------------------------------------------------- cost

const STATES = {
  ok: '', off: '',
  warning: 'Most of the limit is used. After that, simple rules do the work until the first day of next month.',
  stopped: 'The limit is reached. Simple rules do the work until the first day of next month.',
}

function Month({ state, calls }: AssistantPage) {
  if (state.state === 'off') {
    return (
      <section>
        <h2>Cost</h2>
        <p>No outside assistant is connected, so nothing costs money. Simple rules read the messages, and the help page shows the articles that fit best.</p>
        <p className="fine">The owner’s guide of this project explains how to connect one, and how the monthly limit works.</p>
      </section>
    )
  }
  return (
    <section>
      <h2>Cost this month</h2>
      <Meter value={state.percent} label="Used of the monthly limit" words={`${dollars(state.spent)} of ${dollars(state.limit)}`} tone={state.state === 'ok' ? 'usual' : 'act'} />
      {STATES[state.state] && <p>{STATES[state.state]}</p>}
      {state.is_demo && <p className="fine">All visitors of this demo share the limit.</p>}
      <dl className="plain-facts">
        <div><dt>Model</dt><dd>{state.model}</dd></div>
        {calls.map((call) => <div key={call.name}><dt>{call.name}</dt><dd>{call.count}, {dollars(call.cost)}, {call.seconds} s each{call.failed > 0 && `, ${call.failed} without a result`}</dd></div>)}
      </dl>
    </section>
  )
}
