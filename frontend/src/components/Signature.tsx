/** A field to sign with a finger, a pen or the mouse. A typed name counts as well, so nobody needs this field. */

import { type PointerEvent, useRef, useState } from 'react'

/** Lines of points from 0 to 1 inside of the field */
export type SignatureLines = [number, number][][]

const WIDTH = 600
const HEIGHT = 200
const CLOSE = 0.004

export const signaturePath = (lines: SignatureLines, width = WIDTH, height = HEIGHT) =>
  lines.map((line) => `M${line.map(([x, y]) => `${(x * width).toFixed(1)} ${(y * height).toFixed(1)}`).join('L')}`).join('')

export const SignaturePicture = ({ lines, label }: { lines: SignatureLines; label: string }) => (
  <svg className="signature-picture" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={label}><path d={signaturePath(lines)} /></svg>
)

export function Signature({ lines, onChange, label = 'Sign here if you like' }: { lines: SignatureLines; onChange: (lines: SignatureLines) => void; label?: string }) {
  const field = useRef<SVGSVGElement>(null)
  const [now, setNow] = useState<[number, number][] | null>(null)

  function point(event: PointerEvent): [number, number] {
    const box = field.current!.getBoundingClientRect()
    const inside = (value: number) => Math.min(1, Math.max(0, value))
    return [inside((event.clientX - box.left) / box.width), inside((event.clientY - box.top) / box.height)]
  }
  function press(event: PointerEvent): void {
    if (event.button !== 0 || lines.length > 50) return
    event.preventDefault()
    field.current!.setPointerCapture(event.pointerId)
    setNow([point(event)])
  }
  function move(event: PointerEvent): void {
    if (!now) return
    const [x, y] = point(event)
    const [lastX, lastY] = now.at(-1)!
    if (Math.abs(x - lastX) + Math.abs(y - lastY) > CLOSE && now.length < 1500) setNow([...now, [x, y]])
  }
  function release(): void {
    if (now && now.length > 1) onChange([...lines, now])
    setNow(null)
  }
  const drawn = now ? [...lines, now] : lines
  return (
    <div className="signature">
      <svg
        ref={field} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" role="img" aria-label={drawn.length ? 'Your drawn signature' : label}
        onPointerDown={press} onPointerMove={move} onPointerUp={release} onPointerCancel={release}
      >
        <line x1="30" x2={WIDTH - 30} y1="155" y2="155" />
        <path d={signaturePath(drawn)} />
      </svg>
      {drawn.length === 0 && <span className="signature-hint" aria-hidden="true">{label}</span>}
      {lines.length > 0 && <button type="button" className="text-button" onClick={() => onChange([])}>Clear</button>}
    </div>
  )
}
