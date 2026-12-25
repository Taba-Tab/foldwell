/** Forms: every field says what is wrong with it, and nothing that somebody typed is ever lost. */

import { type FormEvent, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes, useId, useState } from 'react'

import type { Problem } from '@/api/client'

import { problemOf } from './Notice'

export type Errors = Record<string, string>
type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement
const isControl = (element: Element): element is Control => element.matches('input, select, textarea')

function complaint(field: Control): string {
  const { validity } = field
  const tooMuch = field.value.trim().length - Number(field.dataset.most ?? Infinity)
  if (tooMuch > 0) return `Please shorten it by ${tooMuch}.`
  if (validity.valid) return ''
  if (validity.valueMissing) return field.dataset.missing ?? (field.type === 'checkbox' ? 'Please confirm this first.' : 'Please fill this in.')
  if (field.type === 'email') return 'This does not look like an email address. Example: ana@example.com'
  if (validity.rangeUnderflow || validity.rangeOverflow) return `Between ${(field as HTMLInputElement).min} and ${(field as HTMLInputElement).max}, please.`
  return field.dataset.wrong ?? 'Please check this.'
}

function lead(form: HTMLFormElement, errors: Errors): void {
  const first = [...form.elements].find((element) => isControl(element) && errors[element.name]) as HTMLElement | undefined
  const closed = first?.closest('[role=tabpanel][hidden]')
  if (!closed) return first?.focus()
  document.getElementById(closed.getAttribute('aria-labelledby')!)?.click()
  requestAnimationFrame(() => first!.focus())
}

/** `send` gets the fields of the form. When it fails, the errors of the server land at their fields. */
export function useForm(send: (values: FormData, button: string) => Promise<void>) {
  const [errors, setErrors] = useState<Errors>({})
  const [problem, setProblem] = useState<Problem | null>(null)
  const [isBusy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault()
    if (isBusy) return
    const form = event.currentTarget
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null
    const found = Object.fromEntries([...form.elements].filter(isControl).map((field) => [field.name, complaint(field)]).filter(([name, text]) => name && text))
    setErrors(found)
    if (Object.keys(found).length) return lead(form, found)
    setBusy(true)
    setProblem(null)
    try {
      await send(new FormData(form), button?.value ?? '')
    } catch (error) {
      const wrong = problemOf(error)
      const named = Object.fromEntries(Object.entries(wrong.fields).map(([name, text]) => [name.split('.').at(-1)!, text]))
      setProblem(wrong)
      setErrors(named)
      requestAnimationFrame(() => lead(form, named))
    } finally {
      setBusy(false)
    }
  }
  return { errors, problem, isBusy, form: { onSubmit: submit, noValidate: true }, setProblem }
}

interface Common { label: ReactNode; name: string; errors?: Errors; help?: ReactNode; isOptional?: boolean }

function Frame({ label, name, errors, help, isOptional, id, children }: Common & { id: string; children: ReactNode }) {
  const error = errors?.[name]
  return (
    <div className={`field${error ? ' is-wrong' : ''}`}>
      <label htmlFor={id}>{label}{isOptional && <span className="optional"> if you like</span>}</label>
      {children}
      {help && <small id={`${id}-help`}>{help}</small>}
      {error && <p className="field-problem" id={`${id}-error`}>{error}</p>}
    </div>
  )
}

function useIds({ name, errors, help }: Common) {
  const id = useId()
  const isWrong = Boolean(errors?.[name])
  return { id, control: { id, name, 'aria-invalid': isWrong || undefined, 'aria-describedby': [help && `${id}-help`, isWrong && `${id}-error`].filter(Boolean).join(' ') || undefined } }
}

/** `unit` stands behind the field. For ears it belongs to the name of the field. */
export function Input({ label, name, errors, help, isOptional, unit = '', ...rest }: Common & { unit?: string } & Omit<InputHTMLAttributes<HTMLInputElement>, 'name'>) {
  const common = { label: unit ? <>{label}<span className="hidden">, {unit}</span></> : label, name, errors, help, isOptional }
  const { id, control } = useIds(common)
  const field = <input {...rest} {...control} />
  return <Frame {...common} id={id}>{unit ? <span className="with-unit">{field}<span aria-hidden="true">{unit}</span></span> : field}</Frame>
}

export function Area({ label, name, errors, help, isOptional, ...rest }: Common & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, 'name'>) {
  const common = { label, name, errors, help, isOptional }
  const { id, control } = useIds(common)
  return <Frame {...common} id={id}><textarea {...rest} {...control} /></Frame>
}

export function Select({ label, name, errors, help, isOptional, options, ...rest }: Common & { options: readonly (readonly [value: string, text: string])[] } & Omit<SelectHTMLAttributes<HTMLSelectElement>, 'name'>) {
  const common = { label, name, errors, help, isOptional }
  const { id, control } = useIds(common)
  return <Frame {...common} id={id}><select {...rest} {...control}>{options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></Frame>
}

export function Check({ label, name, errors, help, ...rest }: Common & Omit<InputHTMLAttributes<HTMLInputElement>, 'name'>) {
  const { id, control } = useIds({ label, name, errors, help })
  const error = errors?.[name]
  return (
    <div className={`check-field${error ? ' is-wrong' : ''}`}>
      <label className="check"><input type="checkbox" {...rest} {...control} /><span>{label}{help && <small id={`${id}-help`}>{help}</small>}</span></label>
      {error && <p className="field-problem" id={`${id}-error`}>{error}</p>}
    </div>
  )
}

/** The text of one field, without spaces around it */
export const read = (values: FormData, name: string) => String(values.get(name) ?? '').trim()
