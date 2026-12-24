/** The paper model of the same drawing. It only shows. Everything can also be done in the plan from above. */

import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from 'react'

import type { Mode, Stage } from '@/paper'
import type { Yard } from '@/plan/draw'
import type { Ground, Piece } from '@/plan/types'

import type { Point } from './usePlan'

interface Props { pieces: Piece[]; ground: Ground; near: Point; yard: Yard | null; mode: Mode; onFail: () => void }

const ROOFS = [['1', 'Roof closed'], ['0.56', 'Half open'], ['0', 'Roof off']] as const

export function Model({ pieces, ground, near, yard, mode, onFail }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const stage = useRef<Stage | null>(null)
  const [isReady, setReady] = useState(false)
  const [roof, setRoof] = useState('0.56')
  const now = useRef({ pieces, ground, yard, mode, onFail })
  now.current = { pieces, ground, yard, mode, onFail }

  useEffect(() => {
    let isGone = false
    void import('@/paper').then(async ({ openStage, allModels }) => {
      if (isGone) return
      const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
      // Trees may stand a little higher than the event, and the buttons need the lower edge.
      const room = (w: number, h: number) => ({ box: { x: w * 0.05, y: h * 0.11, w: w * 0.9, h: h * 0.78 } })
      const found = await openStage(canvas.current!, { mode: now.current.mode, roof: 0.56, calm, room, onLost: () => now.current.onFail() })
      if (isGone) return found?.dispose()
      if (!found) return now.current.onFail()
      stage.current = found
      found.show(now.current.pieces, { ground: now.current.ground, yard: now.current.yard })
      setReady(true)
      found.prepare([...allModels])
    }).catch(() => now.current.onFail())
    return () => {
      isGone = true
      stage.current?.dispose()
      stage.current = null
    }
  }, [])

  useEffect(() => { stage.current?.show(pieces, { ground, near, yard }) }, [pieces, ground, near, yard])
  useEffect(() => { stage.current?.setMode(mode) }, [mode])
  useEffect(() => { stage.current?.setRoof(Number(roof)) }, [roof])

  // -------------------------------------------------------------- turning and zooming

  const fingers = useRef(new Map<number, [number, number]>())
  function press(event: PointerEvent<HTMLCanvasElement>): void {
    fingers.current.set(event.pointerId, [event.clientX, event.clientY])
    event.currentTarget.setPointerCapture(event.pointerId)
  }
  function move(event: PointerEvent): void {
    const before = fingers.current.get(event.pointerId)
    if (!before) return
    const spread = () => {
      const [a, b] = [...fingers.current.values()] as [[number, number], [number, number]]
      return Math.hypot(a[0] - b[0], a[1] - b[1])
    }
    const two = fingers.current.size === 2
    const old = two ? spread() : 0
    fingers.current.set(event.pointerId, [event.clientX, event.clientY])
    if (two) stage.current?.look({ zoom: spread() / Math.max(1, old) })
    else stage.current?.look({ turn: -(event.clientX - before[0]) * 0.3, tilt: (event.clientY - before[1]) * 0.22 })
  }
  const release = (event: PointerEvent) => { fingers.current.delete(event.pointerId) }

  useEffect(() => {
    const target = canvas.current!
    const wheel = (event: WheelEvent) => {
      if (!event.ctrlKey && document.scrollingElement!.scrollHeight > innerHeight + 2) return
      event.preventDefault()
      stage.current?.look({ zoom: Math.exp(-event.deltaY * 0.0013) })
    }
    target.addEventListener('wheel', wheel, { passive: false })
    return () => target.removeEventListener('wheel', wheel)
  }, [])

  function key(event: KeyboardEvent): void {
    if (event.target !== event.currentTarget) return
    const by = { ArrowLeft: { turn: -8 }, ArrowRight: { turn: 8 }, ArrowUp: { tilt: 5 }, ArrowDown: { tilt: -5 }, '+': { zoom: 1.2 }, '=': { zoom: 1.2 }, '-': { zoom: 1 / 1.2 } }[event.key]
    if (!by) return
    event.preventDefault()
    stage.current?.look(by)
  }

  return (
    <div className="model-box" role="group" aria-label="Paper model. The arrow keys turn it, plus and minus zoom." tabIndex={0} onKeyDown={key}>
      <canvas ref={canvas} aria-hidden="true" className={isReady ? 'is-ready' : ''} onPointerDown={press} onPointerMove={move} onPointerUp={release} onPointerCancel={release} />
      {!isReady && <p className="model-wait">The paper is being folded.</p>}
      <div className="model-tools">
        {pieces.some((piece) => piece.kind === 'tent') && (
          <div className="roof" role="group" aria-label="Roof of the tent">
            {ROOFS.map(([value, name]) => <button key={value} type="button" aria-pressed={roof === value} onClick={() => setRoof(value)}>{name}</button>)}
          </div>
        )}
        <div className="zoom" role="group" aria-label="View">
          <button type="button" aria-label="Turn to the left" onClick={() => stage.current?.look({ turn: -20 })}>←</button>
          <button type="button" aria-label="Turn to the right" onClick={() => stage.current?.look({ turn: 20 })}>→</button>
          <button type="button" aria-label="Zoom out" onClick={() => stage.current?.look({ zoom: 1 / 1.3 })}>−</button>
          <button type="button" onClick={() => stage.current?.lookFrom({})}>First view</button>
          <button type="button" aria-label="Zoom in" onClick={() => stage.current?.look({ zoom: 1.3 })}>+</button>
        </div>
      </div>
    </div>
  )
}
