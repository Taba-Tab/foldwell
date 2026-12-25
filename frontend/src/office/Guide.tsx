/** The guide: short answers for customers. They are a part of the website, and the only thing the assistant may answer from. */

import { useId, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'

import { post, put, remove } from '@/api/client'
import type { ArticleChoices, ArticleDetail, ArticleFields, ArticleRow, GuidePage, OpenQuestion, Taught } from '@/api/company'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { Area, Input, useForm } from '@/components/Fields'
import { ProblemNote, problemOf } from '@/components/Notice'

import { PageHead } from './Shell'
import { HistoryList, VersionList } from './history'
import { SaveBar, useChanges } from './saving'

export function Guide({ isOwner }: { isOwner: boolean }) {
  const found = useRead<GuidePage>('/office/guide')
  return (
    <>
      <PageHead title="Guide" lead={`Short answers to what customers ask. ${isOwner ? 'Everything the help page says comes from here.' : 'Only the owner can change them.'}`}>
        {isOwner && <Link className="button button-blue" to="/office/guide/new">New article</Link>}
      </PageHead>
      <Loaded from={found}>
        {({ topics }) => (
          <div className="page-lists guide-lists">
            {topics.map(({ name, articles }) => (
              <section key={name} aria-label={name}>
                <h2>{name}</h2>
                <ul>{articles.map((article) => <Row key={article.id} article={article} isOwner={isOwner} />)}</ul>
              </section>
            ))}
          </div>
        )}
      </Loaded>
    </>
  )
}

const Row = ({ article, isOwner }: { article: ArticleRow; isOwner: boolean }) => (
  <li>
    {isOwner ? <Link to={`/office/guide/${article.id}`}>{article.title}</Link> : <a href={article.path} target="_blank" rel="noopener">{article.title}</a>}
    <span className="fine">{article.start}</span>
    {article.asked > 0 && <span className="fine numbers">{article.asked === 1 ? 'asked once' : `asked ${article.asked} times`}</span>}
  </li>
)

export function Article() {
  const { id } = useParams()
  const found = useRead<ArticleDetail>(`/office/guide/${id}`)
  return <Loaded from={found}>{(article) => <Editor key={article.id} article={article} />}</Loaded>
}

function Editor({ article }: { article: ArticleDetail }) {
  const [said, setSaid] = useState<string>((useLocation().state as { said?: string } | null)?.said ?? '')
  const saving = useSend((body: object) => put<ArticleDetail>(`/office/guide/${article.id}`, body), () => setSaid('Saved. The website shows it now.'))
  return (
    <>
      <PageHead title={article.fields.title} lead={<Link to="/office/guide">All articles</Link>}>
        <a className="button button-second" href={article.path} target="_blank" rel="noopener">See the page</a>
      </PageHead>
      <ArticleForm key={JSON.stringify(article.fields)} article={article} said={said} onSave={async (body) => { await saving.mutateAsync(body) }}>
        <Leaving article={article} />
        {article.history.length > 0 && <section><h2>What has changed</h2><HistoryList lines={article.history} /></section>}
      </ArticleForm>
    </>
  )
}

const EMPTY: ArticleFields = { title: '', topic: '', body: '', other_words: '', address: '' }

/** With a question that found nothing, the article begins with the words of the customer. */
export function NewArticle() {
  const go = useNavigate()
  const choices = useRead<ArticleChoices>('/office/guide/choices')
  const question = (useLocation().state as { question?: OpenQuestion } | null)?.question
  const adding = useSend(async (body: object) => {
    const article = await post<ArticleDetail>('/office/guide', body)
    const taught = question && await post<Taught>(`/office/assistant/questions/${question.id}/teach`, { article: article.id })
    return { article, taught }
  }, ({ article, taught }) => {
    const said = !taught ? 'Saved. The website shows it now.' : taught.is_settled ? 'Saved. The question finds this article now.' : 'Saved, but the question does not find it yet. Add more of its words.'
    void go(`/office/guide/${article.id}`, { replace: true, state: { said } })
  })
  const start = question ? { ...EMPTY, title: question.text.slice(0, 120), other_words: question.words } : EMPTY
  return (
    <>
      <PageHead title="New article" lead={<Link to="/office/guide">All articles</Link>} />
      <Loaded from={choices}>
        {(offered) => (
          <ArticleForm article={{ ...offered, fields: start, versions: [] }} question={question?.text} isNew onSave={async (body) => { await adding.mutateAsync(body) }} />
        )}
      </Loaded>
    </>
  )
}

interface FormProps {
  article: ArticleChoices & Pick<ArticleDetail, 'fields' | 'versions'>; isNew?: boolean; said?: string
  /** What somebody has asked, when the article answers it */
  question?: string
  onSave: (body: Record<string, FormDataEntryValue>) => Promise<void>; children?: React.ReactNode
}

function ArticleForm({ article: { fields, topics, facts, versions }, isNew = false, said, question, onSave, children }: FormProps) {
  const changes = useChanges()
  const [isLooking, setLooking] = useState(false)
  const topicList = useId()
  const { form, errors, problem, isBusy } = useForm((values) => onSave(Object.fromEntries(values)))
  /** Puts a word where the cursor stands in the text. */
  function insert(word: string): void {
    const area = changes.form.ref.current!.elements.namedItem('body') as HTMLTextAreaElement
    area.focus()
    area.setRangeText(`{${word}}`, area.selectionStart, area.selectionEnd, 'end')
    area.dispatchEvent(new Event('input', { bubbles: true }))
  }
  return (
    <div className="item-page">
      <form className="form long-form guide-form" {...form} {...changes.form}>
        {problem && <ProblemNote problem={problem} />}
        {question && <div><h2>Somebody asked</h2><blockquote className="asked">{question}</blockquote></div>}
        <Input label="Question or headline" name="title" errors={errors} defaultValue={fields.title} required minLength={5} maxLength={120} />
        <Input label="Topic" name="topic" errors={errors} defaultValue={fields.topic} required minLength={2} maxLength={60} list={topicList} help="Choose one of the topics, or type a new one." />
        <datalist id={topicList}>{topics.map((topic) => <option key={topic} value={topic} />)}</datalist>
        <div className="text-field">
          <Area
            label="Answer" name="body" errors={errors} defaultValue={fields.body} required minLength={20} rows={12} data-most={6000}
            help={<>An empty line starts a new paragraph. Lines that begin with “- ” become a list. <b>**Two stars**</b> make words strong, and [words](/plan) become a link.</>}
          />
          {versions.length > 1 && <p className="text-foot"><button type="button" className="text-button" onClick={() => setLooking(true)}>Earlier versions</button></p>}
        </div>
        <Area label="Words that find it" name="other_words" errors={errors} defaultValue={fields.other_words} rows={2} data-most={1000} isOptional help="Words that customers use and the answer does not contain. Nobody sees them on the website." />
        <Input label="Address: /questions/" name="address" errors={errors} defaultValue={fields.address} maxLength={80} isOptional={isNew} help={isNew ? 'Left empty, it is made from the headline.' : 'Links to the old address keep working.'} />
        <SaveBar count={changes.count} isBusy={isBusy} said={isNew ? 'Nothing is written yet' : said} button="Save and publish">
          <button type="button" className="button button-second" onClick={() => preview(new FormData(changes.form.ref.current!))}>Preview</button>
        </SaveBar>
      </form>
      <aside>
        <section>
          <h2>Words in braces</h2>
          <p className="fine">They show the numbers of your settings, so an answer never goes out of date. A click puts one into the text.</p>
          <dl className="plain-facts fact-words">
            {Object.entries(facts).map(([name, value]) => <div key={name}><dt><button type="button" className="text-button" onClick={() => insert(name)}>{`{${name}}`}</button></dt><dd>{value}</dd></div>)}
          </dl>
        </section>
        {children}
      </aside>
      {isLooking && (
        <Dialog title="Earlier versions" onClose={() => setLooking(false)}>
          <VersionList versions={versions} onUse={(value) => { setLooking(false); changes.put('body', value) }} />
        </Dialog>
      )}
    </div>
  )
}

/** Opens the page as it would be in a new tab. Nothing is saved for it, the text travels with the form. */
function preview(values: FormData): void {
  const form = Object.assign(document.createElement('form'), { action: '/preview/article', method: 'post', target: '_blank', hidden: true })
  for (const name of ['title', 'topic', 'body']) form.append(Object.assign(document.createElement('input'), { type: 'hidden', name, value: String(values.get(name) ?? '') }))
  document.body.append(form)
  form.submit()
  form.remove()
}

function Leaving({ article }: { article: ArticleDetail }) {
  const go = useNavigate()
  const [isAsking, setAsking] = useState(false)
  const deleting = useSend(() => remove(`/office/guide/${article.id}`), () => { void go('/office/guide', { replace: true }) })
  return (
    <section>
      <h2>Not needed any more?</h2>
      <p className="fine">Links to it will lead to the list of all questions.</p>
      <button type="button" className="text-button" onClick={() => setAsking(true)}>Delete this article</button>
      {isAsking && (
        <Dialog title="Delete this article?" onClose={() => setAsking(false)}>
          {deleting.error && <ProblemNote problem={problemOf(deleting.error)} />}
          <p>“{article.fields.title}” disappears from the website at once. This cannot be undone.</p>
          <div className="dialog-buttons">
            <button type="button" className="button button-blue" disabled={deleting.isPending} onClick={() => deleting.mutate(undefined)}>Delete it</button>
            <button type="button" className="text-button" onClick={() => setAsking(false)}>Keep it</button>
          </div>
        </Dialog>
      )}
    </section>
  )
}
