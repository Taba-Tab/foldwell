/** The plan for setting up. A tap on a piece shows how far it stands from two sides of its tent. */

import { useMemo, useState } from 'react'

import { MeasureLine, PlanDrawing, yardOf } from '@/components/PlanDrawing'
import type { Measure } from '@/plan/measures'
import { pieceName } from '@/plan/names'
import { bounds, extent, isCover } from '@/plan/parts'
import { type Piece, complete, dressed } from '@/plan/types'

import type { CrewStop } from './line'

const feet = (value: number) => `${Math.round(value * 2) / 2} ft`
const inside = (tent: Piece, piece: Piece) => { const [l, t, r, b] = bounds(tent); return piece.x >= l && piece.x <= r && piece.y >= t && piece.y <= b }

/** From the middle of a piece to the left and to the front side of its tent. Without a tent, of the whole plan. */
export function placeOf(piece: Piece, pieces: Piece[]): { left: number; front: number; lines: Measure[]; from: string } {
  const tent = pieces.find((one) => one.kind === 'tent' && inside(one, piece))
  const [l, , , b] = tent ? bounds(tent) : extent(pieces)
  const [left, front] = [piece.x - l, b - piece.y]
  const lines: Measure[] = [
    { from: [l, piece.y], to: [piece.x, piece.y], text: feet(left), at: [l + left / 2, piece.y - 1.7] },
    { from: [piece.x, piece.y], to: [piece.x, b], text: feet(front), at: [piece.x + 1.7, piece.y + front / 2] },
  ]
  return { left, front, lines, from: tent ? 'the tent' : 'the plan' }
}

export function SetupPlan({ stop }: { stop: CrewStop }) {
  const pieces = useMemo(() => dressed(stop.document.pieces.map(complete), stop.document.models), [stop.document])
  const [chosen, setChosen] = useState('')
  const [isLarge, setLarge] = useState(false)
  const piece = pieces.find((one) => one.id === chosen)
  const place = piece && placeOf(piece, pieces)
  const small = pieces.filter((one) => !isCover(one))
  const names = useMemo(() => {
    const items = new Map(stop.items.map((item) => [item.code, item]))
    return new Map(stop.document.pieces.map((one) => [one.id, pieceName(complete(one), items)]))
  }, [stop])
  return (
    <>
      <div className={`crew-plan${isLarge ? ' is-large' : ''}`} tabIndex={0} role="group" aria-label="Setup plan">
        <PlanDrawing pieces={stop.document.pieces} models={stop.document.models} yard={yardOf(stop.document)} label={`Setup plan for ${stop.title}`} measures={!piece}>
          {piece && <rect className="plan-mark" {...boxOf(piece)} />}
          {place?.lines.map((line) => <MeasureLine key={line.text + line.from} measure={line} />)}
          {small.map((one) => <rect key={one.id} className="plan-hit" {...boxOf(one)} onClick={() => setChosen(one.id === chosen ? '' : one.id)} />)}
        </PlanDrawing>
      </div>
      <div className="plan-tools">
        <p role="status">{piece && place ? <><b>{names.get(piece.id)}.</b> Its middle is {feet(place.left)} from the left and {feet(place.front)} from the front of {place.from}.</> : 'Tap a piece, and the plan shows where its middle stands.'}</p>
        <button type="button" className="crew-button" aria-pressed={isLarge} onClick={() => setLarge(!isLarge)}>{isLarge ? 'Smaller' : 'Larger'}</button>
      </div>
      <details className="plan-list">
        <summary>All places as a list</summary>
        <ul>{small.map((one) => { const { left, front } = placeOf(one, pieces); return <li key={one.id}><button type="button" onClick={() => setChosen(one.id)}>{names.get(one.id)}<span className="numbers">{feet(left)} left, {feet(front)} front</span></button></li> })}</ul>
      </details>
      <a className="crew-button" href={`/api/crew/stops/${stop.id}/setup-plan.pdf`} target="_blank" rel="noreferrer">Plan as PDF, needs a signal</a>
    </>
  )
}

function boxOf(piece: Piece): { x: number; y: number; width: number; height: number } {
  const [l, t, r, b] = bounds(piece)
  return { x: l, y: t, width: r - l, height: b - t }
}
