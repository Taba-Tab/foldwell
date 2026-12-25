/** Texts and pictures of the public website: all pages, and one form for each of them. */

import { type ReactNode, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'

import { put, remove } from '@/api/client'
import type { PageRow, PageTexts, TextFact, TextVersion } from '@/api/company'
import { momentText } from '@/api/orders'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { Area, type Errors, Input, read, useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'
import { State } from '@/components/State'

import { PageHead } from './Shell'
import { PictureButton } from './Upload'
import { SaveBar, useChanges } from './saving'

const KINDS: [PageRow['kind'], string][] = [['page', 'Pages'], ['idea', 'Event ideas'], ['area', 'Service area']]
const drafts = (count: number) => (count === 1 ? '1 draft' : `${count} drafts`)

export function Website() {
  const found = useRead<{ pages: PageRow[] }>('/office/website')
  return (
    <>
      <PageHead title="Website" lead="What visitors read and see. A draft is only visible to you, a published text is on the website at once." />
      <Loaded from={found}>
        {({ pages }) => (
          <div className="page-lists">
            {KINDS.map(([kind, name]) => (
              <section key={kind} aria-labelledby={`list-${kind}`}>
                <h2 id={`list-${kind}`}>{name}</h2>
                <ul>
                  {pages.filter((page) => page.kind === kind).map((page) => (
                    <li key={page.key}>
                      <Link to={`/office/website/${page.key}`}>{page.name}</Link>
                      <span className="fine">{page.path}</span>
                      {page.drafts > 0 ? <State tone="wait">{drafts(page.drafts)}</State> : page.changed > 0 && <span className="fine">{page.changed === 1 ? '1 own text' : `${page.changed} own texts`}</span>}
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </Loaded>
    </>
  )
}

export function WebsitePage() {
  const key = useParams()['*'] ?? ''
  const found = useRead<PageTexts>(`/office/website/pages/${key}`)
  return <Loaded from={found}>{(page) => <Editor key={page.key} page={page} />}</Loaded>
}

function Editor({ page }: { page: PageTexts }) {
  const [said, setSaid] = useState('')
  const waiting = page.fields.filter((field) => field.draft !== null).length
  const dropping = useSend(() => remove(`/office/website/drafts/${page.key}`), () => setSaid('The drafts are gone. The website has not changed.'))
  return (
    <>
      <PageHead title={page.name} lead={<Link to="/office/website">All pages</Link>}>
        <a className="button button-second" href={waiting ? `${page.path}?preview=1` : page.path} target="_blank" rel="noopener">{waiting ? 'Preview' : 'See the page'}</a>
      </PageHead>
      <div className="item-page">
        <TextForm key={JSON.stringify(page.fields)} page={page} said={said} hasDrafts={waiting > 0} onSaid={setSaid} />
        <aside>
          {waiting > 0 && (
            <section>
              <h2>{waiting === 1 ? 'One draft is waiting' : `${waiting} drafts are waiting`}</h2>
              <p className="fine">Nobody else can see them. The preview shows the page as it would be.</p>
              <button type="button" className="text-button" disabled={dropping.isPending} onClick={() => dropping.mutate(undefined)}>Throw the drafts away</button>
            </section>
          )}
          {Object.keys(page.facts).length > 0 && (
            <section>
              <h2>Words in braces</h2>
              <p className="fine">They are filled in from the settings, so a text never says another number than the price list.</p>
              <dl className="plain-facts fact-words">{Object.entries(page.facts).map(([name, value]) => <div key={name}><dt>{`{${name}}`}</dt><dd>{value}</dd></div>)}</dl>
            </section>
          )}
          {page.address && <Address page={page} />}
        </aside>
      </div>
    </>
  )
}

interface FormProps { page: PageTexts; said: string; hasDrafts: boolean; onSaid: (words: string) => void }

function TextForm({ page, said, hasDrafts, onSaid }: FormProps) {
  const changes = useChanges()
  const [round, setRound] = useState(0)
  const [old, setOld] = useState<TextFact | null>(null)
  const saving = useSend((body: object) => put<PageTexts>(`/office/website/pages/${page.key}`, body))
  const { form, errors, problem, isBusy } = useForm(async (values, button) => {
    const isPublic = button === 'save'
    const texts = Object.fromEntries(page.fields.map(({ name }) => [name, read(values, name)]))
    await saving.mutateAsync({ texts, is_public: isPublic })
    onSaid(isPublic ? 'Published. The website shows it now.' : 'Draft saved. Only you can see it.')
  })
  function use(field: TextFact, value: string): void {
    const control = changes.form.ref.current?.elements.namedItem(field.name) as HTMLInputElement
    control.value = value
    control.dispatchEvent(new Event('input', { bubbles: true }))
    setOld(null)
    control.focus()
  }
  return (
    <form className="form long-form" {...form} {...changes.form} onReset={() => { changes.form.onReset(); setRound(round + 1) }}>
      {problem && <ProblemNote problem={problem} />}
      {page.fields.map((field) => {
        const Part = field.kind === 'picture' ? PictureField : TextField
        return <Part key={`${field.name}${round}`} field={field} errors={errors}><button type="button" className="text-button" onClick={() => setOld(field)}>Earlier versions</button></Part>
      })}
      <SaveBar count={changes.count} isBusy={isBusy} said={said} button="Publish" isReady={hasDrafts}>
        <button className="button button-second" value="draft" disabled={isBusy || !changes.count}>Save as draft</button>
      </SaveBar>
      {old && <Versions page={page} field={old} onUse={(value) => use(old, value)} onClose={() => setOld(null)} />}
    </form>
  )
}

interface FieldProps { field: TextFact; errors: Errors; children: ReactNode }

const Mark = ({ field }: { field: TextFact }) => (field.draft !== null ? <State tone="wait">Draft</State> : <span>{field.is_original ? 'Original' : 'Own words'}</span>)

function TextField({ field, errors, children }: FieldProps) {
  const value = field.draft ?? field.published
  const [length, setLength] = useState(value.length)
  const shared = { label: field.label, name: field.name, errors, required: true, defaultValue: value, 'data-most': field.most }
  const rows = field.kind === 'list' ? value.split('\n').length + 1 : Math.min(12, Math.max(2, Math.ceil(value.length / 78) + value.split('\n').length - 1))
  return (
    <div className="text-field" onInput={(event) => setLength((event.target as HTMLTextAreaElement).value.length)}>
      {field.kind === 'line' ? <Input {...shared} /> : <Area {...shared} rows={rows} />}
      <p className="text-foot"><Mark field={field} />{(field.draft !== null || !field.is_original) && children}<span className={`numbers${length > field.most ? ' is-over' : ''}`}>{length} of {field.most} characters</span></p>
    </div>
  )
}

/** Nothing in the field means that the page shows the paper model. */
function PictureField({ field, errors, children }: FieldProps) {
  const input = useRef<HTMLInputElement>(null)
  const [id, setId] = useState(field.draft ?? field.published)
  function change(value: string): void {
    input.current!.value = value
    input.current!.dispatchEvent(new Event('input', { bubbles: true }))
  }
  return (
    <div className="text-field own-picture" role="group" aria-label={field.label}>
      <p><b>{field.label}</b></p>
      <input ref={input} name={field.name} defaultValue={id} hidden onInput={(event) => setId(event.currentTarget.value)} />
      {id && <img src={`/api/files/${id}`} alt="Your picture" width={480} height={270} />}
      <div className="dialog-buttons">
        <PictureButton onPicture={async (file) => change(String(file))}>{id ? 'Another picture' : 'Upload a picture'}</PictureButton>
        {id && <button type="button" className="text-button" onClick={() => change('')}>Back to the paper model</button>}
      </div>
      {errors[field.name] && <p className="field-problem">{errors[field.name]}</p>}
      <p className="text-foot"><Mark field={field} />{(field.draft !== null || !field.is_original) && children}</p>
    </div>
  )
}

/** Everything that was published here. The original words are always the last entry. */
function Versions({ page, field, onUse, onClose }: { page: PageTexts; field: TextFact; onUse: (value: string) => void; onClose: () => void }) {
  const found = useRead<{ versions: TextVersion[] }>(`/office/website/history/${page.key}/${field.name}`)
  return (
    <Dialog title={field.label} onClose={onClose}>
      <Loaded from={found}>
        {({ versions }) => (
          <ol className="versions">
            {versions.map(({ value, at, by }, i) => (
              <li key={at ?? 'original'}>
                <span className="fine">{at ? `${momentText(at)}, ${by}` : 'The original'}{i === 0 && ', on the website now'}</span>
                {field.kind === 'picture' ? (value ? <img src={`/api/files/${value}`} alt="" width={240} height={135} /> : <p>The paper model</p>) : <blockquote>{value}</blockquote>}
                <button type="button" className="text-button" onClick={() => onUse(value)}>Use this one</button>
              </li>
            ))}
          </ol>
        )}
      </Loaded>
    </Dialog>
  )
}

function Address({ page }: { page: PageTexts }) {
  const [isSaved, setSaved] = useState(false)
  const saving = useSend((body: object) => put(`/office/website/addresses/${page.key}`, body), () => setSaved(true))
  const { form, errors, problem, isBusy } = useForm(async (values) => { await saving.mutateAsync({ address: read(values, 'address') }) })
  return (
    <section>
      <h2>Address of the page</h2>
      <form className="form" {...form} onInput={() => setSaved(false)}>
        {problem && !problem.fields.address && <ProblemNote problem={problem} />}
        <Input key={page.address} label={page.path.slice(0, page.path.lastIndexOf('/') + 1)} name="address" errors={errors} required minLength={2} maxLength={80} defaultValue={page.address} help="Links to the old address keep working." />
        <div className="dialog-buttons"><button className="small-button" disabled={isBusy}>Change the address</button>{isSaved && <span role="status">Changed</span>}</div>
      </form>
    </section>
  )
}
