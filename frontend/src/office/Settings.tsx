/** Prices, terms, drawing rules, towns, trucks and the company itself. An example shows what a change does before it is saved. */

import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type FormEvent, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'

import { post, put } from '@/api/client'
import type { SettingField, SettingsExample, SettingsPage, TownRow, TruckRow } from '@/api/company'
import { dollars, plainDollars } from '@/api/plans'
import { Dialog } from '@/components/Dialog'
import { type Errors, Input, Select, read, useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'
import { PlanDrawing } from '@/components/PlanDrawing'
import { State } from '@/components/State'
import { Loaded, useRead, useSend } from '@/components/data'
import './settings.css'

import { PageHead } from './Shell'
import { HistoryList } from './history'
import { SaveBar, useChanges } from './saving'

const TABS = [['prices', 'Prices'], ['booking', 'Booking'], ['drawing', 'Drawing'], ['towns', 'Towns'], ['trucks', 'Trucks'], ['company', 'Company']] as const
const LEADS: Record<string, string> = {
  prices: 'These numbers take part in every price. The price of a single item stands in the catalog.',
  booking: 'When money is due, and what comes back after a cancellation. The website, the contract and the emails use the same numbers.',
  drawing: 'The planner draws and checks with these distances.',
  towns: 'Every town has its delivery price and its own page on the website.',
  trucks: 'The truck board warns when a truck is too full or a day is too long.',
  company: 'As it stands on the website, in every email and on every paper.',
}
const SECTIONS: Record<string, string> = { booking: 'Booking', cancel: 'When a customer cancels' }

export function Settings() {
  const { part = 'prices' } = useParams()
  const found = useRead<SettingsPage>('/office/settings')
  return (
    <>
      <PageHead title="Settings" lead={LEADS[part]} />
      <nav className="tabs settings-tabs" aria-label="Parts of the settings">
        {TABS.map(([key, name]) => <Link key={key} to={`/office/settings/${key}`} aria-current={part === key ? 'page' : undefined}>{name}</Link>)}
      </nav>
      <Loaded from={found}>
        {(page) => {
          const fields = page.parts.find(({ key }) => key === part)?.fields
          return (
            <>
              {part === 'towns' && <Towns towns={page.towns} />}
              {fields && <Values key={`${part}${fields.map(({ value }) => value).join('|')}`} part={part} fields={fields} page={page} />}
              {part === 'trucks' && <Trucks trucks={page.trucks} />}
              {page.history.length > 0 && <section className="settings-history" aria-labelledby="changes"><h2 id="changes">Last changes</h2><HistoryList lines={page.history} /></section>}
            </>
          )
        }}
      </Loaded>
    </>
  )
}

const changed = (form: HTMLFormElement, fields: SettingField[]) => {
  const values = new FormData(form)
  return Object.fromEntries(fields.map((field) => [field.key, read(values, field.name)] as const).filter(([key, value]) => value !== fields.find((field) => field.key === key)!.value))
}

/** What was saved last, and where. It stays when the form starts again with the new values. */
let lastSaved = ''

function Values({ part, fields, page }: { part: string; fields: SettingField[]; page: SettingsPage }) {
  const changes = useChanges()
  const [tried, setTried] = useState<Record<string, string>>({})
  const [said] = useState(() => (lastSaved === part ? 'Saved. New quotes use it from now on.' : ''))
  useEffect(() => { lastSaved = '' }, [])
  const saving = useSend((values: object) => put('/office/settings', { values }), () => { lastSaved = part })
  const { form, errors, problem, isBusy } = useForm(async () => { await saving.mutateAsync(changed(changes.form.ref.current!, fields)) })
  const sections = [...new Set(fields.map(({ section }) => section))]
  const hasExample = part === 'prices' || part === 'booking' || part === 'drawing'
  function typed(event: FormEvent<HTMLFormElement>): void {
    changes.form.onInput()
    setTried(changed(event.currentTarget, fields))
  }
  return (
    <div className={hasExample ? 'item-page' : ''}>
      <form className="form long-form settings-form" aria-label={TABS.find(([key]) => key === part)![1]} {...form} {...changes.form} onInput={typed} onReset={() => { changes.form.onReset(); setTried({}) }}>
        {problem && <ProblemNote problem={problem} />}
        {sections.map((section) => (
          <fieldset key={section}>
            {SECTIONS[section] ? <legend>{SECTIONS[section]}</legend> : <legend className="hidden">{TABS.find(([key]) => key === part)![1]}</legend>}
            {fields.filter((field) => field.section === section).map((field) => <Value key={field.key} field={field} errors={errors} />)}
          </fieldset>
        ))}
        <SaveBar count={changes.count} isBusy={isBusy} said={said} />
      </form>
      {hasExample && <Example part={part} values={tried} page={page} />}
    </div>
  )
}

function Value({ field, errors }: { field: SettingField; errors: Errors }) {
  const { name, label, unit, help, kind, value, normal, low, high, is_whole } = field
  const usual = kind === 'number' && value !== normal ? `The usual value is ${normal}.` : ''
  const limits = kind === 'number' ? { min: low, max: high, step: is_whole ? 1 : 'any', 'data-wrong': is_whole ? 'Please write a whole number.' : 'Please write a number like 7.75.', inputMode: is_whole ? 'numeric' as const : 'decimal' as const } : {}
  return <Input label={label} name={name} type={kind} errors={errors} defaultValue={value} unit={kind === 'time' ? '' : unit} help={[help, usual].filter(Boolean).join(' ') || undefined} required {...limits} />
}

// ---------------------------------------------------------------- the example

function Example({ part, values, page }: { part: string; values: Record<string, string>; page: SettingsPage }) {
  const [code, setCode] = useState('wedding')
  const [waited, setWaited] = useState(values)
  useEffect(() => {
    const timer = setTimeout(() => setWaited(values), 350)
    return () => clearTimeout(timer)
  }, [values])
  const { data, error } = useQuery({
    queryKey: ['settings', 'look', code, waited, page.parts], queryFn: () => post<SettingsExample>('/office/settings/look', { values: waited, example: code }),
    placeholderData: keepPreviousData, retry: false,
  })
  const isChanged = Object.keys(waited).length > 0
  const rows = data && ([
    ['Total with tax', dollars(data.now.total), dollars(data.then.total)], ['Due at booking', dollars(data.now.deposit), dollars(data.then.deposit)],
    ['Tent', data.now.tent, data.then.tent], ['Room it takes', data.now.size, data.then.size],
  ] as const)
  return (
    <aside className="setting-example">
      <section aria-labelledby="example">
        <h2 id="example">What it does</h2>
        <Select label="Example" name="example" options={page.examples} value={code} onChange={(event) => setCode(event.target.value)} />
        {rows && (
          <dl className="plain-facts" aria-live="polite">
            {rows.map(([name, now, then]) => <div key={name}><dt>{name}</dt><dd className="numbers">{now !== then && <del>{now}</del>} {then}</dd></div>)}
          </dl>
        )}
        {data && part === 'drawing' && <PlanDrawing pieces={data.then.document.pieces} models={data.then.document.models} label={`Plan with these distances: ${data.then.words}`} />}
        {part === 'drawing' && data?.then.problems.map((text) => <p key={text} className="fine">{text}</p>)}
        <p className="fine">{error ? 'The example waits until every field has a possible value.' : isChanged ? 'Nothing is saved yet.' : 'Change a number, and you see the difference here.'}</p>
      </section>
      <p className="fine">{page.open_orders === 1 ? 'One open order keeps what was agreed.' : `${page.open_orders} open orders keep what was agreed.`} A change counts for new quotes only.</p>
    </aside>
  )
}

// ---------------------------------------------------------------- towns

function Towns({ towns }: { towns: TownRow[] }) {
  const [open, setOpen] = useState<TownRow | 'new' | null>(null)
  return (
    <>
      <table className="list-table town-table">
        <thead><tr><th scope="col">Town</th><th scope="col">ZIP codes</th><th scope="col" className="is-number">Delivery</th><th scope="col" className="is-number">Way</th><td /></tr></thead>
        <tbody>
          {towns.map((town) => (
            <tr key={town.id} className={town.zips.length ? '' : 'is-off'}>
              <th scope="row">{town.zips.length ? <a href={town.path}>{town.name}</a> : town.name}</th>
              <td data-name="ZIP codes">{town.zips.length ? town.zips.join(', ') : <State tone="off">We do not drive there any more</State>}</td>
              <td className="numbers is-number" data-name="Delivery">{plainDollars(town.price)}</td>
              <td className="numbers is-number" data-name="Way">{town.minutes} min</td>
              <td className="is-number"><button type="button" className="text-button" onClick={() => setOpen(town)}>Change <span className="hidden">{town.name}</span></button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="table-end"><button type="button" className="small-button is-main" onClick={() => setOpen('new')}>Add a town</button></p>
      {open && <TownDialog town={open === 'new' ? null : open} onClose={() => setOpen(null)} />}
    </>
  )
}

function TownDialog({ town, onClose }: { town: TownRow | null; onClose: () => void }) {
  const saving = useSend((body: object) => (town ? put(`/office/settings/towns/${town.id}`, body) : post('/office/settings/towns', body)), onClose)
  const { form, errors, problem, isBusy } = useForm(async (values, button) => {
    const zips = button === 'leave' ? [] : read(values, 'zips').split(/[\s,;]+/).filter(Boolean)
    await saving.mutateAsync({ name: read(values, 'name'), zips, price: read(values, 'price'), minutes: Number(read(values, 'minutes')) })
  })
  const isServed = Boolean(town?.zips.length)
  return (
    <Dialog title={town ? town.name : 'Add a town'} onClose={onClose}>
      <form className="form" {...form}>
        {problem && <ProblemNote problem={problem} />}
        <Input label="Name" name="name" errors={errors} defaultValue={town?.name} required minLength={2} maxLength={60} />
        <Input label="ZIP codes" name="zips" errors={errors} defaultValue={town?.zips.join(', ')} required pattern="\s*\d{5}([\s,;]+\d{5})*\s*" data-wrong="Five digits each, for example 92024, 92007." help="The planner finds the town and its price by them." />
        <div className="two-fields">
          <Input label="Delivery and pickup" name="price" type="number" unit="$" min={0} max={10000} step="0.01" errors={errors} defaultValue={town?.price ?? ''} required />
          <Input label="From the warehouse" name="minutes" type="number" unit="minutes" min={1} max={600} step={1} errors={errors} defaultValue={town?.minutes ?? ''} required />
        </div>
        {!town && <p className="fine">The town gets its own page with general words. You can change them under <Link to="/office/website">Website</Link>.</p>}
        {isServed && <p className="fine">Without a ZIP code the town leaves the website and gets no new orders. Its old orders stay as they are.</p>}
        <div className="dialog-buttons">
          <button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : town ? 'Save' : 'Add this town'}</button>
          {isServed && <button className="text-button" value="leave" disabled={isBusy}>Do not drive there any more</button>}
        </div>
      </form>
    </Dialog>
  )
}

// ---------------------------------------------------------------- trucks

function Trucks({ trucks }: { trucks: TruckRow[] }) {
  const [open, setOpen] = useState<TruckRow | 'new' | null>(null)
  return (
    <section className="settings-trucks" aria-labelledby="trucks">
      <h2 id="trucks">Our trucks</h2>
      <table className="list-table town-table">
        <thead><tr><th scope="col">Truck</th><th scope="col" className="is-number">Room</th><th scope="col" className="is-number">Carries</th><th scope="col">State</th><td /></tr></thead>
        <tbody>
          {trucks.map((truck) => (
            <tr key={truck.id} className={truck.is_active ? '' : 'is-off'}>
              <th scope="row">{truck.name}</th>
              <td className="numbers is-number" data-name="Room">{truck.volume.toLocaleString('en-US')} cu ft</td>
              <td className="numbers is-number" data-name="Carries">{truck.weight.toLocaleString('en-US')} lb</td>
              <td data-name="State"><State tone={truck.is_active ? 'ok' : 'off'}>{truck.is_active ? 'In use' : 'Not in use'}</State></td>
              <td className="is-number"><button type="button" className="text-button" onClick={() => setOpen(truck)}>Change <span className="hidden">{truck.name}</span></button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="table-end"><button type="button" className="small-button is-main" onClick={() => setOpen('new')}>Add a truck</button></p>
      {open && <TruckDialog truck={open === 'new' ? null : open} onClose={() => setOpen(null)} />}
    </section>
  )
}

function TruckDialog({ truck, onClose }: { truck: TruckRow | null; onClose: () => void }) {
  const saving = useSend((body: object) => (truck ? put(`/office/settings/trucks/${truck.id}`, body) : post('/office/settings/trucks', body)), onClose)
  const { form, errors, problem, isBusy } = useForm(async (values, button) => {
    const facts = { name: read(values, 'name'), volume: Number(read(values, 'volume')), weight: Number(read(values, 'weight')) }
    await saving.mutateAsync(truck ? { ...facts, is_active: button === 'switch' ? !truck.is_active : truck.is_active } : facts)
  })
  return (
    <Dialog title={truck ? truck.name : 'Add a truck'} onClose={onClose}>
      <form className="form" {...form}>
        {problem && <ProblemNote problem={problem} />}
        <Input label="Name" name="name" errors={errors} defaultValue={truck?.name} required minLength={2} maxLength={40} />
        <div className="two-fields">
          <Input label="Room" name="volume" type="number" unit="cu ft" min={50} max={10000} step={1} errors={errors} defaultValue={truck?.volume ?? ''} required />
          <Input label="Carries" name="weight" type="number" unit="lb" min={500} max={100000} step={1} errors={errors} defaultValue={truck?.weight ?? ''} required />
        </div>
        <div className="dialog-buttons">
          <button className="button button-blue" disabled={isBusy}>{isBusy ? 'One moment' : truck ? 'Save' : 'Add this truck'}</button>
          {truck && <button className="text-button" value="switch" disabled={isBusy}>{truck.is_active ? 'Take it out of use' : 'Use it again'}</button>}
        </div>
      </form>
    </Dialog>
  )
}
