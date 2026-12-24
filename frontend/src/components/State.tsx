import type { ReactNode } from 'react'

/** ok: free or paid. wait: something is still open. act: a person has to do something now. off: over. */
export type Tone = 'ok' | 'wait' | 'act' | 'off'

export const State = ({ tone, children }: { tone: Tone; children: ReactNode }) => <span className={`state state-${tone}`}>{children}</span>

const ORDER_TONES: Record<string, Tone> = {
  quote: 'wait', held: 'wait', booked: 'ok', delivered: 'ok', picked_up: 'ok', closed: 'off', expired: 'off', cancelled: 'off',
}
export const orderTone = (state: string, needsPerson = ''): Tone => (needsPerson ? 'act' : (ORDER_TONES[state] ?? 'wait'))
