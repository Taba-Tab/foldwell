/** The paper model as a module without React. Website, planner and picture tools use it in the same way. */

import { MODEL_CODES } from './kits'
import { Stage, type StageOptions } from './stage'
import { Words } from './words'

export type { Mode } from './light'
export type { Box, Room, View } from './camera'
export { FIRST_VIEW } from './camera'
export { Stage }
export type { Show, StageOptions } from './stage'

/** Opens the stage, or returns null when this browser has no WebGL 2. Then the still picture stays. */
export async function openStage(canvas: HTMLCanvasElement, options: StageOptions): Promise<Stage | null> {
  if (!('WebGL2RenderingContext' in window)) return null
  await Words.fonts()
  try {
    const stage = new Stage(canvas, options)
    stage.resize()
    return stage
  } catch {
    return null
  }
}

export const allModels = MODEL_CODES
