import type { StopCard } from '@/api/office'
import type { Tone } from '@/components/State'

/** Done is green, on the way is butter, not started is an empty circle, and a late one needs a person. */
export const stopTone = (stop: Pick<StopCard, 'state' | 'is_late'>): Tone =>
  stop.state === 'done' ? 'ok' : stop.is_late ? 'act' : stop.state === 'planned' || stop.state === 'cancelled' ? 'off' : 'wait'
