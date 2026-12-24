/** One run of the page "Try to break it", as the server measured it. */

import { post } from './client'

/** won: it came true. refused: the app said no. work: done in the background or asked afterwards. wrong: should not have happened. */
export type Tone = 'won' | 'refused' | 'work' | 'wrong'

export interface Lane { who: string; start: number; end: number; words: string; tone: Tone }
export interface Step { at: number; side: 'sent' | 'app'; text: string }
export interface Count { what: string; wanted: string; got: string; ok: boolean }

export interface Run {
  scenario: string
  ok: boolean
  before: string
  steps: Step[]
  lanes: Lane[]
  counts: Count[]
  letter: { title: string; subject: string; text: string } | null
  prepared: number
  milliseconds: number
  at: string
  record: { runs: number; held: number }
}

export const attack = (scenario: string, message = '') => post<Run>(`/proof/${scenario}`, { message })
