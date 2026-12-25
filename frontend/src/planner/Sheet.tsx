/** The plan from above as a workbench. Everything can be done here with a mouse, with fingers and with the keyboard. */

import { type KeyboardEvent, type PointerEvent, memo, useEffect, useMemo, useRef, useState } from 'react'

import { Lines, MeasureLine } from '@/components/PlanDrawing'
import { type Frame, type Paths, type Yard, frameOf, piecePaths } from '@/plan/draw'
import { measuresOf } from '@/plan/measures'
import { bounds, footprint, isCover } from '@/plan/parts'
import type { Piece } from '@/plan/types'

import { ARROWS, distanceLine, neighbor, together } from './geometry'

interface Props {
  pieces: Piece[]
  yard: Yard | null
  chosen: string | null
  /** Pieces with a problem */
  marked: ReadonlySet<string>
  /** A tent moves without the things that stand in it. */
  alone: boolean
  label: string
  nameOf: (piece: Piece) => string
  onChoose: (id: string | null) => void
  onMove: (ids: string[], dx: number, dy: number, key: string) => void
  onTurn: (by: number) => void
  onCopy: () => void
  onRemove: () => void
  say: (text: string) => void
}

interface Drag { id: string; ids: string[]; start: [number, number]; dx: number; dy: number }
interface Eye { scale: number; x: number; y: number }

const WHOLE: Eye = { scale: 1, x: 0, y: 0 }
const LARGEST = 6

/** Equal tables have equal lines, so each kind of piece is calculated once. */
const cache = new Map<string, Paths>()
function pathsOf(piece: Piece): Paths {
  const { id: _id, x: _x, y: _y, turn: _turn, ...shape } = piece
  const key = JSON.stringify(shape)
  let paths = cache.get(key)
  if (!paths) {
    if (cache.size > 400) cache.clear()
    paths = piecePaths(piece)
    cache.set(key, paths)
  }
  return paths
}

const PieceLines = memo(function PieceLines({ paths }: { paths: Paths }) {
  return <Lines paths={paths} />
})

/** Keeps the size of the drawing calm while somebody moves pieces: it only changes when something would leave the sheet, or when much is empty. */
function useCalmFrame(pieces: Piece[], yard: Yard | null): Frame {
  const last = useRef<Frame | null>(null)
  return useMemo(() => {
    const next = frameOf(pieces, yard, 7)
    const old = last.current
    const isInside = old && next[0] >= old[0] - 5 && next[1] >= old[1] - 5 && next[0] + next[2] <= old[0] + old[2] + 5 && next[1] + next[3] <= old[1] + old[3] + 5
    if (old && isInside && next[2] * next[3] > old[2] * old[3] * 0.72) return old
    last.current = next
    return next
  }, [pieces, yard])
}

export function Sheet(props: Props) {
  const { pieces, yard, chosen, marked, alone, nameOf, say } = props
  const svg = useRef<SVGSVGElement>(null)
  const frame = useCalmFrame(pieces, yard)
  const [eye, setEye] = useState(WHOLE)
  const [drag, setDrag] = useState<Drag | null>(null)
  const [held, setHeld] = useState(false)
  const session = useRef(0)
  const fingers = useRef(new Map<number, [number, number]>())
  const pan = useRef<{ x: number; y: number; eye: Eye } | null>(null)
  const pinch = useRef<{ distance: number; scale: number } | null>(null)

  const ordered = useMemo(() => [...pieces.filter(isCover), ...pieces.filter((piece) => !isCover(piece))], [pieces])
  const lines = useMemo(() => measuresOf(pieces), [pieces])
  const first = ordered.find((piece) => !isCover(piece)) ?? ordered[0]
  const active = pieces.find((piece) => piece.id === chosen) ?? first

  const box: Frame = useMemo(() => {
    const [w, h] = [frame[2] / eye.scale, frame[3] / eye.scale]
    return [frame[0] + (frame[2] - w) / 2 + eye.x, frame[1] + (frame[3] - h) / 2 + eye.y, w, h]
  }, [frame, eye])

  function zoom(scale: number, x = eye.x, y = eye.y): void {
    const next = Math.min(LARGEST, Math.max(1, scale))
    const [mx, my] = [(frame[2] * (1 - 1 / next)) / 2, (frame[3] * (1 - 1 / next)) / 2]
    setEye({ scale: next, x: Math.min(mx, Math.max(-mx, x)), y: Math.min(my, Math.max(-my, y)) })
  }
  useEffect(() => { setEye(WHOLE) }, [frame])

  /** Feet on the sheet under a point of the screen */
  function feet(x: number, y: number): [number, number] {
    const matrix = svg.current!.getScreenCTM()!.inverse()
    return [matrix.a * x + matrix.e, matrix.d * y + matrix.f]
  }

  // The wheel zooms only when the page itself has nothing to scroll, or together with the Ctrl key like everywhere else.
  const zoomNow = useRef(zoom)
  zoomNow.current = zoom
  const eyeNow = useRef(eye)
  eyeNow.current = eye
  useEffect(() => {
    const target = svg.current!
    const wheel = (event: WheelEvent) => {
      const page = document.scrollingElement!
      if (!event.ctrlKey && page.scrollHeight > innerHeight + 2) return
      event.preventDefault()
      zoomNow.current(eyeNow.current.scale * Math.exp(-event.deltaY * 0.0016))
    }
    target.addEventListener('wheel', wheel, { passive: false })
    return () => target.removeEventListener('wheel', wheel)
  }, [])

  // -------------------------------------------------------------- mouse and fingers

  function pressPiece(event: PointerEvent, piece: Piece): void {
    if (event.button !== 0 || pinch.current) return
    const isChosen = piece.id === chosen
    props.onChoose(piece.id)
    setHeld(true)
    session.current++
    // With a finger, the first touch chooses. So nobody moves a table while scrolling the page.
    if (event.pointerType === 'touch' && !isChosen) return
    event.stopPropagation()
    svg.current!.setPointerCapture(event.pointerId)
    setDrag({ id: piece.id, ids: together(piece, pieces, alone), start: feet(event.clientX, event.clientY), dx: 0, dy: 0 })
  }

  function press(event: PointerEvent<SVGSVGElement>): void {
    fingers.current.set(event.pointerId, [event.clientX, event.clientY])
    if (fingers.current.size === 2) {
      const [a, b] = [...fingers.current.values()] as [[number, number], [number, number]]
      pinch.current = { distance: Math.hypot(a[0] - b[0], a[1] - b[1]), scale: eye.scale }
      pan.current = null
      setDrag(null)
    } else if (event.target === event.currentTarget || (event.target as Element).classList.contains('paper')) {
      if (event.button !== 0) return
      if (chosen) props.onChoose(null)
      setHeld(false)
      if (eye.scale > 1) {
        pan.current = { x: event.clientX, y: event.clientY, eye }
        svg.current!.setPointerCapture(event.pointerId)
      }
    }
  }

  function move(event: PointerEvent<SVGSVGElement>): void {
    if (fingers.current.has(event.pointerId)) fingers.current.set(event.pointerId, [event.clientX, event.clientY])
    if (pinch.current && fingers.current.size === 2) {
      const [a, b] = [...fingers.current.values()] as [[number, number], [number, number]]
      zoom((pinch.current.scale * Math.hypot(a[0] - b[0], a[1] - b[1])) / pinch.current.distance)
    } else if (drag) {
      const [x, y] = feet(event.clientX, event.clientY)
      const [dx, dy] = [Math.round(x - drag.start[0]), Math.round(y - drag.start[1])]
      if (dx !== drag.dx || dy !== drag.dy) setDrag({ ...drag, dx, dy })
    } else if (pan.current) {
      const perPixel = 1 / svg.current!.getScreenCTM()!.a
      zoom(pan.current.eye.scale, pan.current.eye.x - (event.clientX - pan.current.x) * perPixel, pan.current.eye.y - (event.clientY - pan.current.y) * perPixel)
    }
  }

  function release(event: PointerEvent<SVGSVGElement>): void {
    fingers.current.delete(event.pointerId)
    if (fingers.current.size < 2) pinch.current = null
    pan.current = null
    if (drag && event.type === 'pointerup' && (drag.dx || drag.dy)) props.onMove(drag.ids, drag.dx, drag.dy, `move ${session.current}`)
    setDrag(null)
  }

  // -------------------------------------------------------------- keyboard

  const focusOn = (id: string) => requestAnimationFrame(() => svg.current?.querySelector<SVGGElement>(`[data-piece="${CSS.escape(id)}"]`)?.focus())

  function key(event: KeyboardEvent): void {
    if (!active) return
    const arrow = ARROWS[event.key]
    const isPlain = !event.ctrlKey && !event.metaKey && !event.altKey
    if (arrow) {
      event.preventDefault()
      if (held && chosen) {
        const by = event.shiftKey ? 5 : 1
        props.onMove(together(active, pieces, alone), arrow[0] * by, arrow[1] * by, `move ${session.current}`)
        return
      }
      const next = neighbor(active, pieces, arrow)
      if (next) {
        props.onChoose(next.id)
        focusOn(next.id)
      }
    } else if ((event.key === 'Enter' || event.key === ' ') && isPlain) {
      event.preventDefault()
      if (!chosen) props.onChoose(active.id)
      session.current++
      setHeld(!held)
      say(held ? `${nameOf(active)} put down.` : `${nameOf(active)} picked up. The arrow keys move it by 1 foot, with Shift by 5 feet.`)
    } else if (event.key === 'Escape') {
      if (drag) setDrag(null)
      else if (held) {
        setHeld(false)
        say(`${nameOf(active)} put down.`)
      } else props.onChoose(null)
    } else if (event.key.toLowerCase() === 'r' && isPlain) {
      props.onTurn(event.shiftKey ? -15 : 15)
    } else if ((event.key === 'Delete' || event.key === 'Backspace') && chosen) {
      event.preventDefault()
      const next = neighbor(active, pieces, [-1, 0]) ?? neighbor(active, pieces, [1, 0]) ?? pieces.find((piece) => piece.id !== active.id)
      props.onRemove()
      if (next) focusOn(next.id)
    } else if (event.key.toLowerCase() === 'c' && isPlain && chosen) {
      props.onCopy()
    }
  }

  // -------------------------------------------------------------- drawing

  const moved = (piece: Piece): Piece => (drag?.ids.includes(piece.id) ? { ...piece, x: piece.x + drag.dx, y: piece.y + drag.dy } : piece)
  const place = (piece: Piece) => `translate(${piece.x} ${piece.y})${piece.turn ? ` rotate(${piece.turn})` : ''}`
  const chosenPiece = chosen ? pieces.find((piece) => piece.id === chosen) : undefined
  const shown = chosenPiece && moved(chosenPiece)
  const still = drag ? pieces.filter((piece) => !drag.ids.includes(piece.id)) : pieces
  const distance = shown && (drag || held) ? distanceLine(shown, still) : null
  const [left, top] = [frame[0] + 8, frame[1] + 8]

  return (
    <div className="sheet-box">
      <svg
        ref={svg} className={`plan-sheet work-sheet${drag ? ' is-dragging' : ''}${eye.scale > 1 ? ' is-zoomed' : ''}`} viewBox={box.join(' ')} role="group" aria-label={props.label}
        aria-describedby="sheet-keys" onPointerDown={press} onPointerMove={move} onPointerUp={release} onPointerCancel={release} onKeyDown={key}
      >
        <defs>
          <pattern id="feet" width="10" height="10" patternUnits="userSpaceOnUse">
            <path className="grid-fine" d="M2 0V10M4 0V10M6 0V10M8 0V10M0 2H10M0 4H10M0 6H10M0 8H10" />
            <path className="grid-main" d="M0 0V10M0 0H10" />
          </pattern>
        </defs>
        <rect className="paper" x={frame[0] - 600} y={frame[1] - 600} width={frame[2] + 1200} height={frame[3] + 1200} fill="url(#feet)" />
        {yard && <rect className="yard" x={yard.x - yard.width / 2} y={yard.y - yard.depth / 2} width={yard.width} height={yard.depth} />}
        {ordered.map((piece) => {
          const at = moved(piece)
          // Small things are as easy to hit as a chair.
          const [w, d] = footprint(piece).map((side) => Math.max(side, 3)) as [number, number]
          const isChosen = piece.id === chosen
          return (
            <g
              key={piece.id} data-piece={piece.id} data-kind={piece.kind} className={`piece${isChosen ? ' is-chosen' : ''}${marked.has(piece.id) ? ' is-marked' : ''}`}
              transform={place(at)} role="button" aria-pressed={isChosen && held} tabIndex={piece.id === active?.id ? 0 : -1}
              aria-label={`${nameOf(piece)}, ${Math.round(bounds(piece)[0] - left)} ft from the left, ${Math.round(bounds(piece)[1] - top)} ft from the back`}
              onPointerDown={(event) => pressPiece(event, piece)}
              onFocus={() => { if (piece.id !== chosen && document.activeElement?.matches(':focus-visible')) { props.onChoose(piece.id); setHeld(false) } }}
            >
              <rect className="touch" x={-w / 2} y={-d / 2} width={w} height={d} />
              {!isCover(piece) && <PieceLines paths={pathsOf(piece)} />}
            </g>
          )
        })}
        {pieces.filter(isCover).map((piece) => (
          <g key={piece.id} className={`cover${piece.id === chosen ? ' is-chosen' : ''}`} transform={place(moved(piece))}><PieceLines paths={pathsOf(piece)} /></g>
        ))}
        {!drag && lines.map((measure) => <MeasureLine key={`${measure.from}${measure.to}`} measure={measure} />)}
        {shown && <Frame piece={shown} held={held} />}
        {distance && <g className="distance"><MeasureLine measure={distance} /></g>}
      </svg>
      <p id="sheet-keys" className="sheet-keys">
        {held && chosen
          ? <><b>Picked up.</b> Arrow keys move it by 1 ft, with Shift by 5 ft. R turns, C copies, Delete removes. Enter puts it down.</>
          : <>Click a piece and drag it. With the keyboard, the arrow keys go from piece to piece, and Enter picks one up.</>}
      </p>
      <div className="zoom" role="group" aria-label="Size of the drawing">
        <button type="button" aria-label="Zoom out" disabled={eye.scale <= 1} onClick={() => zoom(eye.scale / 1.5)}>−</button>
        <button type="button" disabled={eye.scale <= 1} onClick={() => setEye(WHOLE)}>Whole plan</button>
        <button type="button" aria-label="Zoom in" disabled={eye.scale >= LARGEST} onClick={() => zoom(eye.scale * 1.5, shown ? shown.x - frame[0] - frame[2] / 2 : eye.x, shown ? shown.y - frame[1] - frame[3] / 2 : eye.y)}>+</button>
      </div>
    </div>
  )
}

/** The frame around the chosen piece, a little larger than the piece itself */
function Frame({ piece, held }: { piece: Piece; held: boolean }) {
  const [w, d] = footprint(piece)
  const edge = 0.7
  return <rect className={`choice${held ? ' is-held' : ''}`} transform={`translate(${piece.x} ${piece.y}) rotate(${piece.turn})`} x={-w / 2 - edge} y={-d / 2 - edge} width={w + 2 * edge} height={d + 2 * edge} />
}
