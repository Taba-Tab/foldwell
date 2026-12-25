/** Items from a spreadsheet: choose a file, match its columns, look at every row, import in one step, and undo it. */

import { type ChangeEvent, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { type Problem, download, post, put } from '@/api/client'
import type { ListDetail, ListFacts, ListRow } from '@/api/company'
import { momentText } from '@/api/orders'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State, type Tone } from '@/components/State'

import { PageHead, Pages } from './Shell'

const count = (number: number, one: string, many: string) => (number === 1 ? `1 ${one}` : `${number.toLocaleString('en-US')} ${many}`)

/** "6 new, 2 changed, 10 left out" */
function summary({ counts, state }: ListFacts): string {
  if (state === 'open') return ''
  const parts: [number | undefined, string][] = [[counts.new, 'new'], [counts.change, 'changed'], [counts.wrong, 'left out']]
  return parts.filter(([number]) => number).map(([number, word]) => `${number} ${word}`).join(', ')
}

const STATES: Record<ListFacts['state'], [Tone, string]> = { open: ['wait', 'Not imported yet'], done: ['ok', 'Imported'], undone: ['off', 'Undone'] }
const EXAMPLES = [
  ['items.csv', 'A good list', 'Six new items, and two items that change.'],
  ['items-ten-mistakes.csv', 'A list with ten typical mistakes', 'Every mistake is found, in its line and its column.'],
] as const

export function ImportStart() {
  const navigate = useNavigate()
  const found = useRead<{ lists: ListFacts[] }>('/office/imports')
  const [problem, setProblem] = useState<Problem | null>(null)
  const sending = useSend((file: File) => {
    const body = new FormData()
    body.append('file', file, file.name)
    return post<{ id: number }>('/office/imports', body)
  }, ({ id }) => void navigate(`/office/catalog/import/${id}`))
  function take(event: ChangeEvent<HTMLInputElement>): void {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (file) sending.mutate(file)
  }
  /** An example goes the same way as a file from the computer. */
  async function open(name: string): Promise<void> {
    const file = await fetch(`/examples/${name}`)
    sending.mutate(new File([await file.blob()], name, { type: 'text/csv' }))
  }
  const refused = problem ?? (sending.error && problemOf(sending.error))
  return (
    <>
      <PageHead title="Import a list" lead="Items from a spreadsheet. You see what every row would do before anything is saved, and you can undo it afterwards." />
      {refused && <ProblemNote problem={refused} />}
      <div className="import-start">
        <section aria-labelledby="own-list">
          <h2 id="own-list">Your own list</h2>
          <p>Save the sheet as a CSV file. Its first line names the columns, and each line below it is one item. The code decides: a code that we know changes this item, and any other code adds a new one.</p>
          <div className="dialog-buttons">
            <label className="button button-blue file-button">{sending.isPending ? 'Reading the file' : 'Choose a CSV file'}<input type="file" accept=".csv,text/csv,text/plain" disabled={sending.isPending} onChange={take} /></label>
            <button type="button" className="text-button" onClick={() => download('/office/exports/catalog', {}, 'foldwell-catalog.csv').then(() => setProblem(null), (error) => setProblem(problemOf(error)))}>Download today&rsquo;s catalog</button>
          </div>
          <p className="fine">Today&rsquo;s catalog has the right columns. Change some prices in it, and bring it back.</p>
        </section>
        <section aria-labelledby="examples">
          <h2 id="examples">Two lists to try</h2>
          <ul className="example-lists">
            {EXAMPLES.map(([file, name, words]) => (
              <li key={file}>
                <p><b>{name}</b><span className="fine">{words}</span></p>
                <button type="button" className="small-button" disabled={sending.isPending} onClick={() => void open(file)}>Try it <span className="hidden">{name}</span></button>
                <a href={`/examples/${file}`} download>Download <span className="hidden">{name}</span></a>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <Loaded from={found}>
        {({ lists }) => lists.length > 0 && (
          <section className="former-lists" aria-labelledby="former">
            <h2 id="former">Lists so far</h2>
            <table className="list-table">
              <thead><tr><th scope="col">File</th><th scope="col">When</th><th scope="col">What happened</th><th scope="col">State</th></tr></thead>
              <tbody>
                {lists.map((list) => (
                  <tr key={list.id}>
                    <th scope="row"><Link to={`/office/catalog/import/${list.id}`}>{list.file_name}</Link></th>
                    <td data-name="When">{momentText(list.done_at ?? list.at)}<span className="fine"> {list.by}</span></td>
                    <td data-name="What happened">{summary(list) || count(list.counts.open ?? 0, 'row to look at', 'rows to look at')}</td>
                    <td data-name="State"><State tone={STATES[list.state][0]}>{STATES[list.state][1]}</State></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </Loaded>
    </>
  )
}

export function ImportPage() {
  const { id } = useParams()
  const [onlyWrong, setOnlyWrong] = useState(false)
  const [page, setPage] = useState(1)
  const found = useRead<ListDetail>(`/office/imports/${id}?wrong=${onlyWrong}&page=${page}`, { keeps: true })
  function show(wrong: boolean): void {
    setOnlyWrong(wrong)
    setPage(1)
  }
  return (
    <Loaded from={found}>
      {(list) => {
        const wrong = list.counts.wrong ?? 0
        return (
          <>
            <PageHead title={list.file_name} lead={<Link to="/office/catalog/import">All lists</Link>} />
            {list.state === 'done' && <Done list={list} />}
            {list.state === 'undone' && <p className="notice">This import was undone. The catalog is as it was before, except for what somebody has changed later.</p>}
            <div className={list.state === 'open' ? 'item-page import-page' : 'import-page'}>
              <div>
                <div className="filters">
                  <Counts list={list} />
                  {wrong > 0 && (
                    <div className="chips" role="group" aria-label="Rows">
                      <button type="button" aria-pressed={!onlyWrong} onClick={() => show(false)}>All rows</button>
                      <button type="button" aria-pressed={onlyWrong} onClick={() => show(true)}>Only mistakes</button>
                    </div>
                  )}
                </div>
                <Rows list={list} />
                <Pages page={list.page} pages={list.pages} onPage={setPage} />
                {list.state === 'open' && <RunBar list={list} />}
              </div>
              {list.state === 'open' && <aside><Matching list={list} /></aside>}
            </div>
          </>
        )
      }}
    </Loaded>
  )
}

const ACTIONS: Record<RowName, [Tone, string]> = { new: ['ok', 'New item'], change: ['wait', 'Change'], same: ['off', 'No change'], wrong: ['act', 'Mistake'] }
type RowName = Exclude<ListRow['action'], 'open'>

function Counts({ list: { counts, state } }: { list: ListDetail }) {
  const isDone = state !== 'open'
  const parts: [RowName, string][] = [
    ['new', count(counts.new ?? 0, 'new item', 'new items')], ['change', count(counts.change ?? 0, 'item changes', 'items change')],
    ['same', `${counts.same ?? 0} stay as they are`], ['wrong', `${count(counts.wrong ?? 0, 'row', 'rows')} ${isDone ? 'left out' : 'with a mistake'}`],
  ]
  return <p className="import-counts" role="status">{parts.filter(([key]) => counts[key]).map(([key, words]) => <State key={key} tone={ACTIONS[key][0]}>{words}</State>)}</p>
}

const Rows = ({ list: { rows } }: { list: ListDetail }) => (
  <table className="list-table import-table">
    <thead><tr><th scope="col" className="is-number">Line</th><th scope="col">Item</th><th scope="col">What it does</th></tr></thead>
    <tbody>
      {rows.map((row) => {
        const [tone, words] = ACTIONS[row.action as RowName]
        return (
          <tr key={row.line}>
            <td data-name="Line" className="is-number">{row.line}</td>
            <th scope="row"><b>{row.name || 'Without a name'}</b><span>{row.code || 'without a code'}</span></th>
            <td data-name="What it does">
              <State tone={tone}>{words}</State>
              {row.changes.map(([what, before, after]) => <p key={what}>{what}: {before ? <del>{before}</del> : 'nothing'} → {after || 'nothing'}</p>)}
              {row.problems.map(({ column, text }) => <p key={column}><b>{column}:</b> {text}</p>)}
            </td>
          </tr>
        )
      })}
    </tbody>
  </table>
)

/** Which column of the file belongs to which of our fields. A new choice checks all rows again at once. */
function Matching({ list }: { list: ListDetail }) {
  const saving = useSend((columns: Record<string, number | null>) => put(`/office/imports/${list.id}/columns`, { columns }))
  const chosen = Object.fromEntries(list.fields.map(({ key, column }) => [key, column]))
  const missing = list.fields.filter((field) => field.is_needed && field.column === null)
  return (
    <section aria-labelledby="columns">
      <h2 id="columns">Columns of your file</h2>
      <p className="fine">{missing.length ? `New items also need: ${missing.map((field) => field.label).join(', ')}.` : 'All columns that a new item needs are there.'}</p>
      {saving.error && <ProblemNote problem={problemOf(saving.error)} />}
      <div className="matching">
        {list.fields.map(({ key, label, is_needed, column }) => (
          <label key={key}>
            <span>{label}{is_needed && <abbr title="needed for a new item"> *</abbr>}</span>
            <select value={column ?? ''} disabled={saving.isPending} onChange={(event) => saving.mutate({ ...chosen, [key]: event.target.value === '' ? null : Number(event.target.value) })}>
              <option value="">Not in this file</option>
              {list.columns.map(({ title, sample }, i) => <option key={i} value={i}>{title || `Column ${i + 1}`}{sample && ` (${sample.slice(0, 24)})`}</option>)}
            </select>
          </label>
        ))}
      </div>
      <p className="fine">An empty cell leaves a known item as it is. * needed for new items</p>
    </section>
  )
}

function RunBar({ list }: { list: ListDetail }) {
  const [good, wrong] = [(list.counts.new ?? 0) + (list.counts.change ?? 0), list.counts.wrong ?? 0]
  const running = useSend(() => post(`/office/imports/${list.id}/run`, { rows: good }), () => scrollTo(0, 0))
  const words = !good ? 'No row of this list would change anything.' : wrong ? `${count(wrong, 'row with a mistake is', 'rows with mistakes are')} left out.` : 'All rows are fine.'
  return (
    <div className="save-bar">
      {running.error && <ProblemNote problem={problemOf(running.error)} />}
      <p>{words}</p>
      <Link to="/office/catalog/import">Choose another file</Link>
      <button type="button" className="button button-blue" disabled={!good || running.isPending} onClick={() => running.mutate(undefined)}>{running.isPending ? 'Importing' : `Import ${count(good, 'row', 'rows')}`}</button>
    </div>
  )
}

function Done({ list }: { list: ListDetail }) {
  const [isAsking, setAsking] = useState(false)
  const undoing = useSend(() => post(`/office/imports/${list.id}/undo`), () => setAsking(false))
  const [added, changed] = [list.counts.new ?? 0, list.counts.change ?? 0]
  return (
    <div className="notice notice-ok import-done">
      <p><b>Imported.</b> {summary(list)}. The planner, the website and the stock know it already. <span className="fine">{momentText(list.done_at!)}, {list.by}</span></p>
      <div className="dialog-buttons">
        <Link className="small-button" to="/office/catalog">See the catalog</Link>
        <button type="button" className="text-button" onClick={() => setAsking(true)}>Undo this import</button>
      </div>
      {isAsking && (
        <Dialog title="Undo this import?" onClose={() => setAsking(false)}>
          {undoing.error && <ProblemNote problem={problemOf(undoing.error)} />}
          {added > 0 && <p>{count(added, 'new item disappears', 'new items disappear')}. This works as long as no order has used {added === 1 ? 'it' : 'them'}.</p>}
          {changed > 0 && <p>{count(changed, 'changed item gets its', 'changed items get their')} old values back. What somebody has changed since then stays.</p>}
          <div className="dialog-buttons">
            <button type="button" className="button button-blue" disabled={undoing.isPending} onClick={() => undoing.mutate(undefined)}>Undo it</button>
            <button type="button" className="text-button" onClick={() => setAsking(false)}>Keep it</button>
          </div>
        </Dialog>
      )}
    </div>
  )
}
