import { type ReactNode, useEffect, useId, useRef } from 'react'

interface Props {
  title: string
  children: ReactNode
  onClose: () => void
  className?: string
}

/** The window of the browser itself: it keeps the focus inside, closes with Escape and gives the focus back. */
export function Dialog({ title, children, onClose, className = '' }: Props) {
  const box = useRef<HTMLDialogElement>(null)
  const id = useId()
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const dialog = box.current!
    const before = document.activeElement
    dialog.showModal()
    return () => {
      dialog.close()
      if (before instanceof HTMLElement || before instanceof SVGElement) before.focus()
    }
  }, [])
  return (
    <dialog
      ref={box} className={`dialog ${className}`} aria-labelledby={id}
      onCancel={(event) => { event.preventDefault(); close.current() }}
      onMouseDown={(event) => { if (event.target === box.current) close.current() }}
    >
      <div className="dialog-body">
        <header><h2 id={id}>{title}</h2><button type="button" className="close" aria-label="Close" onClick={() => close.current()}>×</button></header>
        {children}
      </div>
    </dialog>
  )
}
