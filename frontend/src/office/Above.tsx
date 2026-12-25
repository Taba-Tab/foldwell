/** One item from above, as it stands on a plan. It fills the small sheet, whether it is a chair or a tent. */

import { Lines } from '@/components/PlanDrawing'
import { drawingPaths } from '@/plan/draw'
import { reach } from '@/plan/parts'
import { complete } from '@/plan/types'

export function Above({ model, label }: { model: string; label?: string }) {
  const [left, top, right, bottom] = reach(model)
  const edge = Math.max(right - left, (bottom - top) * 1.4) * 0.14
  return (
    <svg className="plan-sheet" viewBox={`${left - edge} ${top - edge} ${right - left + 2 * edge} ${bottom - top + 2 * edge}`} role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <Lines paths={drawingPaths([complete({ id: 'one', kind: 'single', size: model, x: 0, y: 0 })])} />
    </svg>
  )
}
