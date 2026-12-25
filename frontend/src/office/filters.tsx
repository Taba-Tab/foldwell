/** The filters of a list stand in the address. So the back button keeps them, and a colleague can open the same list. */

import { type FormEvent, type ReactNode, useEffect, useId, useState } from 'react'
import { useSearchParams } from 'react-router'

type Options = readonly (readonly [value: string, name: string])[]

export function useFilters<K extends string>(...names: K[]) {
  const [asked, setAsked] = useSearchParams()
  const values = Object.fromEntries(names.map((name) => [name, asked.get(name) ?? ''])) as Record<K, string>
  /** Every new filter starts again on page 1. */
  function ask(changes: Partial<Record<K | 'page', string>>): void {
    const next = new URLSearchParams(asked)
    for (const [name, value] of Object.entries({ page: '', ...changes })) {
      if (value) next.set(name, value)
      else next.delete(name)
    }
    setAsked(next, { replace: 'text' in changes })
  }
  return { values, ask, clear: () => setAsked({}), query: new URLSearchParams({ ...values, page: asked.get('page') ?? '1' }).toString() }
}

export function SearchField({ label, placeholder, value, onSearch }: { label: string; placeholder: string; value: string; onSearch: (text: string) => void }) {
  const id = useId()
  const [typed, setTyped] = useState(value)
  useEffect(() => setTyped(value), [value])
  const search = (event: FormEvent) => { event.preventDefault(); onSearch(typed.trim()) }
  return (
    <form role="search" onSubmit={search}>
      <label className="hidden" htmlFor={id}>{label}</label>
      <input id={id} type="search" value={typed} placeholder={placeholder} onChange={(event) => { setTyped(event.target.value); if (!event.target.value) onSearch('') }} />
      <button className="small-button">Search</button>
    </form>
  )
}

export const Picker = ({ label, value, options, onChoose }: { label: string; value: string; options: Options; onChoose: (value: string) => void }) => (
  <label>{label} <select value={value} onChange={(event) => onChoose(event.target.value)}>{options.map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>
)

export const Chips = ({ label, value, options, onChoose }: { label: string; value: string; options: Options; onChoose: (value: string) => void }) => (
  <div className="chips" role="group" aria-label={label}>
    {options.map(([key, name]) => <button key={key} type="button" aria-pressed={value === key} onClick={() => onChoose(key)}>{name}</button>)}
  </div>
)

export const NothingFits = ({ children, onClear }: { children: ReactNode; onClear: () => void }) => (
  <p className="empty">{children} <button type="button" className="text-button" onClick={onClear}>Show everything</button></p>
)
