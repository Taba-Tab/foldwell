/** Every item with its price and its number. The office looks things up here, and the owner changes them. */

import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { put } from '@/api/client'
import type { CatalogPage, GroupRow, ItemRow } from '@/api/company'
import { dollars } from '@/api/plans'
import { Loaded, useRead, useSend } from '@/components/data'
import { Dialog } from '@/components/Dialog'
import { Area, Input, read, useForm } from '@/components/Fields'
import { ProblemNote } from '@/components/Notice'
import { State } from '@/components/State'

import { Above } from './Above'
import { PageHead } from './Shell'

export function Catalog({ isOwner }: { isOwner: boolean }) {
  const [asked, setAsked] = useSearchParams()
  const [text, group, old] = [asked.get('text') ?? '', asked.get('group') ?? '', asked.get('old') === 'true']
  const [editing, setEditing] = useState<GroupRow | null>(null)
  const query = new URLSearchParams({ text, group, old: String(old) })
  const found = useRead<CatalogPage>(`/office/catalog?${query}`, { keeps: true })
  function ask(changes: Record<string, string>): void {
    const next = new URLSearchParams(asked)
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    setAsked(next, { replace: true })
  }
  const lead = found.data && `${found.data.count} items to rent. ${isOwner ? 'A new price counts for new quotes, never for orders that exist.' : 'Only the owner can change items and prices.'}`
  return (
    <>
      <PageHead title="Catalog" lead={lead}>
        {isOwner && <><Link className="button button-second" to="/office/catalog/import">Import a list</Link><Link className="button button-blue" to="/office/catalog/new">Add an item</Link></>}
      </PageHead>
      <div className="filters">
        <label className="grow">Item <input type="search" value={text} placeholder="Name or code" onChange={(event) => ask({ text: event.target.value })} /></label>
        <label>Group <select value={group} onChange={(event) => ask({ group: event.target.value })}><option value="">All groups</option>{found.data?.names.map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select></label>
        {(old || Boolean(found.data?.old)) && <label className="inline-check"><input type="checkbox" checked={old} onChange={(event) => ask({ old: event.target.checked ? 'true' : '' })} /> Also what we do not rent any more</label>}
      </div>
      <Loaded from={found}>
        {({ groups }) => {
          const full = groups.filter((one) => one.items.length)
          if (!full.length) return <p className="empty">No item fits. Try a shorter word.</p>
          return (
            <table className="list-table catalog-table">
              <thead><tr><td /><th scope="col">Item</th><th scope="col" className="is-number">Price</th><th scope="col" className="is-number">Setting up</th><th scope="col" className="is-number">We own</th><th scope="col" className="is-number">Cleaning</th></tr></thead>
              {full.map((one) => (
                <tbody key={one.code}>
                  <tr className="list-group"><th scope="rowgroup" colSpan={6}>{one.name}{isOwner && <button type="button" className="text-button" onClick={() => setEditing(one)}>Change this group</button>}</th></tr>
                  {one.items.map((item) => <Row key={item.code} item={item} />)}
                </tbody>
              ))}
            </table>
          )
        }}
      </Loaded>
      {editing && <GroupWindow group={editing} onClose={() => setEditing(null)} />}
    </>
  )
}

const days = (count: number) => (count === 1 ? '1 day' : `${count} days`)

const Row = ({ item }: { item: ItemRow }) => (
  <tr className={item.is_active ? '' : 'is-off'}>
    <td className="small-picture">{item.picture ? <img src={item.picture} alt="" width={76} height={61} loading="lazy" /> : <Above model={item.model} />}</td>
    <th scope="row"><Link to={`/office/catalog/${item.code}`}>{item.name}</Link><span>{item.is_active ? item.size_text : <State tone="off">Not rented any more</State>}</span></th>
    <td data-name="Price" className="is-number">{dollars(item.price)}</td>
    <td data-name="Setting up" className="is-number">{item.setup_included ? 'included' : Number(item.setup_price) ? dollars(item.setup_price) : 'not needed'}</td>
    <td data-name="We own" className="is-number">{item.owned.toLocaleString('en-US')}</td>
    <td data-name="Cleaning" className="is-number">{days(item.cleaning_days)}</td>
  </tr>
)

function GroupWindow({ group, onClose }: { group: GroupRow; onClose: () => void }) {
  const saving = useSend((body: object) => put(`/office/catalog/groups/${group.code}`, body), onClose)
  const { form, errors, problem, isBusy } = useForm(async (values) => {
    await saving.mutateAsync({ name: read(values, 'name'), summary: read(values, 'summary'), address: read(values, 'address') })
  })
  return (
    <Dialog title={group.name} onClose={onClose}>
      <form className="form" {...form}>
        {problem && <ProblemNote problem={problem} />}
        <Input label="Name of the group" name="name" errors={errors} required minLength={2} maxLength={60} defaultValue={group.name} />
        <Area label="One sentence for customers" name="summary" errors={errors} maxLength={200} rows={3} defaultValue={group.summary} />
        <Input label="Address on the website" name="address" errors={errors} required maxLength={80} defaultValue={group.address} help="Small letters and hyphens. Links to the old address keep working." />
        <div className="dialog-buttons">
          <button className="button button-blue" disabled={isBusy}>{isBusy ? 'Saving' : 'Save'}</button>
          <a href={group.path} target="_blank" rel="noopener">See it on the website</a>
        </div>
      </form>
    </Dialog>
  )
}
