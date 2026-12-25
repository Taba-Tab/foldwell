/** The end of a long form: how much is not saved yet, and the button for it. It stays in sight while somebody scrolls. */

import { useEffect, useRef, useState } from 'react'

const isChanged = (field: Element): boolean => {
  if (field instanceof HTMLSelectElement) return [...field.options].some((option) => option.selected !== option.defaultSelected)
  if (field instanceof HTMLInputElement && (field.type === 'checkbox' || field.type === 'radio')) return field.checked !== field.defaultChecked
  return (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) && field.value !== field.defaultValue
}

/** Counts the fields that differ from what was loaded, and asks before somebody leaves the page with them. */
export function useChanges() {
  const [count, setCount] = useState(0)
  const form = useRef<HTMLFormElement>(null)
  const look = () => setCount([...(form.current?.elements ?? [])].filter(isChanged).length)
  useEffect(() => {
    if (!count) return
    const leaving = (event: BeforeUnloadEvent) => event.preventDefault()
    const clicked = (event: MouseEvent) => {
      const link = (event.target as Element).closest('a')
      if (!link || link.target === '_blank' || event.ctrlKey || event.metaKey || confirm('Leave this page? Your changes are not saved yet.')) return
      event.preventDefault()
      event.stopPropagation()
    }
    addEventListener('beforeunload', leaving)
    document.addEventListener('click', clicked, true)
    return () => {
      removeEventListener('beforeunload', leaving)
      document.removeEventListener('click', clicked, true)
    }
  }, [count])
  return {
    count,
    form: { ref: form, onInput: look, onReset: () => requestAnimationFrame(look) },
  }
}

interface Props { count: number; isBusy: boolean; said?: string; button?: string }

export const SaveBar = ({ count, isBusy, said = '', button = 'Save' }: Props) => (
  <div className="save-bar">
    <p role="status">{isBusy ? 'Saving' : count ? `${count} ${count === 1 ? 'change is' : 'changes are'} not saved yet` : said || 'Everything is saved'}</p>
    {count > 0 && <button type="reset" className="text-button">Undo</button>}
    <button className="button button-blue" disabled={isBusy || !count}>{button}</button>
  </div>
)
