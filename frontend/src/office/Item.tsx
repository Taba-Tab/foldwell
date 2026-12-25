/** One item: what customers read, what it costs, how much room it needs, and how many there are. */

import { type ReactNode, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { post, put, remove } from '@/api/client'
import type { ItemChoices, ItemDetail, ItemFields } from '@/api/company'
import { dollars } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { Area, type Errors, Input, Select, read, useForm } from '@/components/Fields'
import { ProblemNote, problemOf } from '@/components/Notice'
import { State } from '@/components/State'

import { Above } from './Above'
import { PageHead } from './Shell'
import { ChangeForm } from './Stock'
import { PictureButton } from './Upload'
import { HistoryList } from './history'
import { SaveBar, useChanges } from './saving'

const today = () => new Date().toISOString().slice(0, 10)
const path = (code: string) => `/office/catalog/items/${code}`

export function Item({ isOwner }: { isOwner: boolean }) {
  const { code = '' } = useParams()
  const found = useRead<ItemDetail>(path(code))
  const choices = useRead<ItemChoices>('/office/catalog/choices', { on: isOwner })
  return (
    <Loaded from={found}>
      {(item) => (
        <>
          <PageHead title={item.name} lead={<><State tone={item.is_active ? 'ok' : 'off'}>{item.is_active ? 'In the catalog' : 'Not rented any more'}</State> <span className="numbers">{item.code}</span></>}>
            {item.is_active && <a className="button button-second" href={item.path} target="_blank" rel="noopener">See it on the website</a>}
          </PageHead>
          {isOwner ? <Loaded from={choices}>{(offered) => <Owner item={item} choices={offered} />}</Loaded> : <Office item={item} />}
        </>
      )}
    </Loaded>
  )
}

/** For the office: the same facts without a form */
function Office({ item }: { item: ItemDetail }) {
  const { fields } = item
  const rows: [string, ReactNode][] = [
    ['Price', dollars(item.price)],
    ['Setting up', item.setup_included ? 'Included in the price' : Number(item.setup_price) ? `${dollars(item.setup_price)} each` : 'Not needed'],
    ['Price of a new one', dollars(fields.replace_price)],
    ['We own', <>{item.owned}. <Link to={`/office/stock?text=${encodeURIComponent(item.name)}`}>See the free days</Link></>],
    ['Cleaning', `${item.cleaning_days} ${item.cleaning_days === 1 ? 'day' : 'days'} after the pickup`],
    ['Size', `${Number(fields.width)} × ${Number(fields.depth)} × ${Number(fields.height)} ft`],
    ['In the truck', `${Number(fields.weight)} lb and ${Number(fields.volume)} cu ft for each piece`],
    ['Included', fields.included],
    ['How many', fields.need_text],
  ]
  return (
    <div className="item-page">
      <dl className="plain-facts">{rows.filter(([, value]) => value).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      <aside><Looks item={item} model={item.model} /></aside>
    </div>
  )
}

function Owner({ item, choices }: { item: ItemDetail; choices: ItemChoices }) {
  const [said, setSaid] = useState('')
  const [model, setModel] = useState(item.model)
  const saving = useSend((body: object) => put<ItemDetail>(path(item.code), body), () => setSaid('Saved. New quotes use it from now on.'))
  return (
    <div className="item-page">
      <ItemForm
        key={JSON.stringify(item.fields)} fields={item.fields} choices={choices} own={item.is_own ? item.code : ''} said={said}
        onLook={setModel} onSave={async (body) => { await saving.mutateAsync(body) }}
      />
      <aside>
        <Looks item={item} model={item.is_own ? item.model : model}>
          <Picture item={item} />
        </Looks>
        <section>
          <h2>We own {item.owned}</h2>
          <ChangeForm key={item.owned} facts={{ code: item.code, owned: item.owned, day: today() }} kind="owned" onDone={() => {}} />
          <p><Link to={`/office/stock?text=${encodeURIComponent(item.name)}`}>Free days, repairs and partners</Link></p>
        </section>
        <Leaving item={item} />
        {item.history.length > 0 && <section><h2>What has changed</h2><HistoryList lines={item.history} /></section>}
      </aside>
    </div>
  )
}

/** The picture of the website and the drawing from above. Both show what customers see. */
function Looks({ item, model, children }: { item: ItemDetail; model: string; children?: ReactNode }) {
  return (
    <section className="item-looks">
      {item.picture && <img src={item.picture} alt={`${item.name}, as on the website`} width={480} height={385} />}
      <Above model={model} label={`${item.name} from above`} />
      {!item.picture && <p className="fine">Customers see this drawing until there is a picture.</p>}
      {children}
    </section>
  )
}

function Picture({ item }: { item: ItemDetail }) {
  const saving = useSend((file: number | null) => post<ItemDetail>(`${path(item.code)}/picture`, { file_id: file }))
  return (
    <div className="dialog-buttons">
      <PictureButton onPicture={(id) => saving.mutateAsync(id)}>{item.picture_id ? 'Another picture' : 'Use my own picture'}</PictureButton>
      {item.picture_id && item.is_own && <button type="button" className="text-button" disabled={saving.isPending} onClick={() => saving.mutate(null)}>Back to the paper model</button>}
      {item.picture_id && !item.is_own && <button type="button" className="text-button" disabled={saving.isPending} onClick={() => saving.mutate(null)}>Take it away</button>}
    </div>
  )
}

/** Items that orders have used stay for ever, but nobody has to rent them again. */
function Leaving({ item }: { item: ItemDetail }) {
  const go = useNavigate()
  const [isAsking, setAsking] = useState(false)
  const switching = useSend((isActive: boolean) => post<ItemDetail>(`${path(item.code)}/active`, { is_active: isActive }))
  const deleting = useSend(() => remove(path(item.code)), () => { void go('/office/catalog', { replace: true }) })
  const error = switching.error ?? deleting.error
  return (
    <section>
      <h2>{item.is_active ? 'Not renting it any more?' : 'Out of the catalog'}</h2>
      {error && <ProblemNote problem={problemOf(error)} />}
      {item.why_it_stays ? <p className="fine">{item.why_it_stays}</p> : (
        <>
          <p className="fine">{item.is_active ? 'It disappears from the website and from the planner. Orders that already have it keep it.' : 'Customers cannot see it. Orders that already have it keep it.'}</p>
          <div className="dialog-buttons">
            <button type="button" className="small-button" disabled={switching.isPending} onClick={() => switching.mutate(!item.is_active)}>{item.is_active ? 'Take it out of the catalog' : 'Rent it again'}</button>
            {!item.is_own && !item.is_used && <button type="button" className="text-button" onClick={() => setAsking(true)}>Delete it</button>}
          </div>
        </>
      )}
      {isAsking && (
        <Dialog title={`Delete ${item.name}?`} onClose={() => setAsking(false)}>
          <p>No order has used it, so nothing else changes. This cannot be undone.</p>
          <div className="dialog-buttons">
            <button type="button" className="button button-blue" disabled={deleting.isPending} onClick={() => deleting.mutate(undefined)}>Delete it</button>
            <button type="button" className="text-button" onClick={() => setAsking(false)}>Keep it</button>
          </div>
        </Dialog>
      )}
    </section>
  )
}

// -------------------------------------------------------------- the form

const EMPTY: ItemFields = {
  name: '', group: '', summary: '', included: '', size_text: '', need_text: '', price: '', setup_included: false, setup_price: '0', replace_price: '', width: '', depth: '', height: '',
  weight: '', volume: '', setup_minutes: '0', cleaning_days: 1, guests_per_piece: null, substitutes: [], drawn_like: '', address: '',
}

/** 14.50 stays 14.50, and 5.00 ft become 5 ft. */
const short = (value: string | null) => (value === null || value === '' ? '' : String(Number(value)))

function bodyOf(values: FormData): Record<string, unknown> {
  const text = (name: string) => read(values, name)
  const names = ['name', 'group', 'summary', 'included', 'size_text', 'need_text', 'price', 'replace_price', 'width', 'depth', 'height', 'weight', 'volume', 'address', 'drawn_like']
  return {
    ...Object.fromEntries(names.map((name) => [name, text(name)])),
    ...Object.fromEntries(['setup_price', 'setup_minutes', 'cleaning_days'].map((name) => [name, text(name) || '0'])),
    setup_included: text('setup_included') === 'yes',
    guests_per_piece: text('guests_per_piece') || null,
    substitutes: values.getAll('substitutes').filter(Boolean),
  }
}

/** How the item looks from above while somebody still types its size */
const modelOf = (values: FormData) => read(values, 'drawn_like') || `box:${['width', 'depth', 'height'].map((name) => Math.min(100, Number(read(values, name)) || 2)).join('x')}`

interface FormProps {
  fields: ItemFields
  choices: ItemChoices
  /** The code of an item that came with its own drawing, or nothing */
  own: string
  said?: string
  /** The first fields of a new item */
  children?: (errors: Errors) => ReactNode
  onLook: (model: string) => void
  onSave: (body: Record<string, unknown>) => Promise<void>
}

function ItemForm({ fields, choices, own, said, children, onLook, onSave }: FormProps) {
  const changes = useChanges()
  const { form, errors, problem, isBusy } = useForm(async (values) => {
    const more = Object.fromEntries(['code', 'owned'].filter((name) => values.has(name)).map((name) => [name, read(values, name)]))
    await onSave({ ...bodyOf(values), ...more })
  })
  const input = { errors }
  const number = { type: 'number', inputMode: 'decimal', step: '0.01', min: '0', errors } as const
  const instead = [...fields.substitutes, '', '', ''].slice(0, Math.max(3, fields.substitutes.length))
  const others: [string, string][] = [['', 'Nothing'], ...choices.items.filter(([code]) => code !== own)]
  return (
    <form className="form long-form" {...form} {...changes.form} onInput={(event) => { changes.form.onInput(); onLook(modelOf(new FormData(event.currentTarget))) }}>
      {problem && <ProblemNote problem={problem} />}
      <fieldset>
        <legend>What customers read</legend>
        <div className="two-fields">
          <Input {...input} label="Name" name="name" required minLength={2} maxLength={120} defaultValue={fields.name} />
          <Select {...input} label="Group" name="group" options={choices.groups} defaultValue={fields.group} />
        </div>
        {children?.(errors)}
        <Area {...input} label="One or two sentences" name="summary" maxLength={300} rows={2} defaultValue={fields.summary} />
        <div className="two-fields">
          <Input {...input} label="Size in words" name="size_text" maxLength={60} defaultValue={fields.size_text} placeholder="60 inches across" />
          <Input {...input} label="Address on the website" name="address" maxLength={80} defaultValue={fields.address} placeholder="Made from the name" help={fields.address && 'Links to the old address keep working.'} />
        </div>
        <Area {...input} label="What is included" name="included" maxLength={300} rows={2} defaultValue={fields.included} />
        <Area {...input} label="How many do I need?" name="need_text" maxLength={300} rows={2} defaultValue={fields.need_text} help="One practical hint on the page of the item" />
      </fieldset>
      <fieldset>
        <legend>Price</legend>
        <div className="four-fields">
          <Input {...number} label="For the event, in dollars" name="price" required max="1000000" defaultValue={fields.price} />
          <Select {...input} label="Setting it up" name="setup_included" options={[['yes', 'is in the price'], ['no', 'costs extra']]} defaultValue={fields.setup_included ? 'yes' : 'no'} />
          <Input {...number} label="Setting up, for each" name="setup_price" max="1000000" defaultValue={fields.setup_price} help="0 when nothing has to be set up" />
          <Input {...number} label="Price of a new one" name="replace_price" required max="1000000" defaultValue={fields.replace_price} help="The most that a damage can cost" />
        </div>
      </fieldset>
      <fieldset>
        <legend>For the drawing, the stock and the trucks</legend>
        <div className="four-fields">
          <Input {...number} label="Width in ft" name="width" required min="0.01" max="100" defaultValue={short(fields.width)} />
          <Input {...number} label="Depth in ft" name="depth" required min="0.01" max="100" defaultValue={short(fields.depth)} />
          <Input {...number} label="Height in ft" name="height" required min="0.01" max="40" defaultValue={short(fields.height)} />
          <Input {...number} label="Guests per piece" name="guests_per_piece" min="0.01" max="10000" defaultValue={short(fields.guests_per_piece)} help="1 for a chair, 8 for a table" />
          <Input {...number} label="Weight in lb" name="weight" required min="0.01" max="10000" defaultValue={short(fields.weight)} />
          <Input {...number} label="Room in the truck, cu ft" name="volume" required min="0.01" max="2000" defaultValue={short(fields.volume)} />
          <Input {...number} label="Minutes to set up" name="setup_minutes" max="2000" defaultValue={short(fields.setup_minutes)} />
          <Input {...input} label="Days for cleaning" name="cleaning_days" type="number" min="0" max="30" defaultValue={fields.cleaning_days} help="Counts for new orders" />
        </div>
        {own ? <input type="hidden" name="drawn_like" value={fields.drawn_like} /> : (
          <Select {...input} label="Looks like" name="drawn_like" options={[['', 'A plain box with its size'], ...choices.patterns]} defaultValue={fields.drawn_like} help="In the plan and in the paper model. A chair that looks like one of our chairs can stand at every table." />
        )}
        <div className="field" role="group" aria-label="What can take its place">
          <span>When it is not free, offer</span>
          <div className="three-fields">
            {instead.map((code, i) => <select key={i} name="substitutes" aria-label={`Choice ${i + 1}`} defaultValue={code}>{others.map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select>)}
          </div>
          {errors.substitutes && <p className="field-problem">{errors.substitutes}</p>}
        </div>
      </fieldset>
      <SaveBar count={changes.count} isBusy={isBusy} said={said} button={children ? 'Add this item' : 'Save'} />
    </form>
  )
}

/** A new item is everywhere at once: on the website, in the planner, in the stock and on the trucks. */
export function NewItem() {
  const go = useNavigate()
  const choices = useRead<ItemChoices>('/office/catalog/choices')
  const [model, setModel] = useState('box:2x2x2')
  const saving = useSend((body: object) => post<ItemDetail>('/office/catalog/items', body), (item) => { void go(`/office/catalog/${item.code}`, { replace: true }) })
  return (
    <>
      <PageHead title="A new item" lead="Customers can rent it as soon as it is saved." />
      <Loaded from={choices}>
        {(offered) => (
          <div className="item-page">
            <ItemForm fields={{ ...EMPTY, group: offered.groups[0]![0] }} choices={offered} own="" said="Nothing is saved yet" onLook={setModel} onSave={async (body) => { await saving.mutateAsync(body) }}>
              {(errors) => (
                <div className="two-fields">
                  <Input label="Code for lists" name="code" errors={errors} maxLength={40} placeholder="Made from the name" help="It never changes. Example: fire-pit" />
                  <Input label="We own" name="owned" type="number" min="0" max="5000" errors={errors} required defaultValue="" />
                </div>
              )}
            </ItemForm>
            <aside>
              <section className="item-looks">
                <h2>From above</h2>
                <Above model={model} label="The new item from above" />
                <p className="fine">You can add a picture after saving.</p>
              </section>
            </aside>
          </div>
        )}
      </Loaded>
    </>
  )
}
