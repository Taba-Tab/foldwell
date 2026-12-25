/** The end of a long form: how much is not saved yet, and the button for it. It stays in sight while somebody scrolls. */

import { type ReactNode, useEffect, useRef, useState } from 'react'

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
  /** Writes into a field as if somebody had typed it. */
  function put(name: string, value: string): void {
    const field = form.current!.elements.namedItem(name) as HTMLInputElement
    field.value = value
    field.dispatchEvent(new Event('input', { bubbles: true }))
    field.focus()
  }
  return {
    count, put,
    form: { ref: form, onInput: look, onReset: () => requestAnimationFrame(look) },
  }
}

interface Props {
  count: number
  isBusy: boolean
  /** What the last saving did */
  said?: string
  button?: string
  /** Also without a change in the form, for example because a draft is waiting */
  isReady?: boolean
  /** More buttons, before the main one */
  children?: ReactNode
}

export function SaveBar({ count, isBusy, said = '', button = 'Save', isReady = false, children }: Props) {
  const words = useRef<HTMLParagraphElement>(null)
  // After saving, the form starts again with the new values. The keyboard goes on where it was.
  useEffect(() => { if (said && document.activeElement === document.body) words.current?.focus({ preventScroll: true }) }, [said])
  return (
    <div className="save-bar">
      <p role="status" ref={words} tabIndex={-1}>{isBusy ? 'Saving' : count ? `${count} ${count === 1 ? 'change is' : 'changes are'} not saved yet` : said || 'Everything is saved'}</p>
      {count > 0 && <button type="reset" className="text-button">Undo</button>}
      {children}
      <button className="button button-blue" value="save" disabled={isBusy || !(count || isReady)}>{button}</button>
    </div>
  )
}
