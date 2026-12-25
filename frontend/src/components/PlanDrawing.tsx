/** A plan from above that only shows: small blue sheets in the portal, the office and the crew view. */

import { type ReactNode, useMemo } from 'react'

import { LOOKS, type Paths, type Yard, drawingPaths, frameOf } from '@/plan/draw'
import { type Measure, measuresOf } from '@/plan/measures'
import { type Models, type PlanDocument, type SentPiece, complete, dressed } from '@/plan/types'

export const Lines = ({ paths }: { paths: Paths }) => <>{LOOKS.map((look) => paths[look] && <path key={look} className={look} d={paths[look]} />)}</>

export function MeasureLine({ measure: { from, to, text, at } }: { measure: Measure }) {
  const upright = from[0] === to[0]
  return (
    <g className="measure">
      <line x1={from[0]} y1={from[1]} x2={to[0]} y2={to[1]} />
      <text x={at[0]} y={at[1]} transform={upright ? `rotate(-90 ${at[0]} ${at[1]})` : undefined}>{text}</text>
    </g>
  )
}

export const yardOf = (document: Pick<PlanDocument, 'answers' | 'yard_x' | 'yard_y'>): Yard | null =>
  document.answers.yard ? { ...document.answers.yard, x: document.yard_x ?? 0, y: document.yard_y ?? 0 } : null

interface Props {
  pieces: SentPiece[]
  yard?: Yard | null
  /** What the drawing shows, in words. Without it, the drawing is only decoration. */
  label?: string
  measures?: boolean
  edge?: number
  /** How items of the owner look. Every document of a plan brings it along. */
  models?: Models
  children?: ReactNode
}

export function PlanDrawing({ pieces, yard = null, label, measures = false, edge = 3, models, children }: Props) {
  const whole = useMemo(() => dressed(pieces.map(complete), models), [pieces, models])
  const paths = useMemo(() => drawingPaths(whole), [whole])
  const frame = frameOf(whole, yard, measures ? Math.max(edge, 7) : edge)
  return (
    <svg className="plan-sheet" viewBox={frame.join(' ')} role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {yard && <rect className="yard" x={yard.x - yard.width / 2} y={yard.y - yard.depth / 2} width={yard.width} height={yard.depth} />}
      <Lines paths={paths} />
      {measures && measuresOf(whole).map((measure) => <MeasureLine key={`${measure.from}${measure.to}`} measure={measure} />)}
      {children}
    </svg>
  )
}
