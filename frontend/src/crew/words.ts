/** The few words of the crew view, in one place */

import type { CrewStop, Kind, Report } from './line'

/** The next step of a stop: what the phone reports, and what the large button says */
const DELIVERY: Record<string, [Kind, string]> = {
  planned: ['loaded', 'Everything is loaded'], loaded: ['leave', 'We are leaving'], on_the_way: ['arrive', 'We are there'], arrived: ['work_done', 'It is set up'], work_done: ['sign', 'Customer signs'],
}
const PICKUP: Record<string, [Kind, string]> = {
  planned: ['leave', 'We are leaving'], loaded: ['leave', 'We are leaving'], on_the_way: ['arrive', 'We are there'], arrived: ['work_done', 'Counted and loaded'], work_done: ['sign', 'Customer signs'],
}
export const nextStep = (stop: CrewStop, state: string) => (stop.kind === 'pickup' ? PICKUP : DELIVERY)[state]

const STATES: Record<string, string> = { planned: 'Not started', loaded: 'Loaded', on_the_way: 'On the way', arrived: 'We are there', work_done: 'Set up', done: 'Done', cancelled: 'Cancelled by the office' }
export const stateWords = (stop: CrewStop, state: string) => (stop.kind === 'pickup' && state === 'work_done' ? 'Counted' : (STATES[state] ?? state))

export const PROBLEMS = [['broken', 'Something is broken'], ['missing', 'Something is missing'], ['place', 'The place does not fit'], ['late', 'We are late'], ['problem', 'Something else']] as const

export function reportWords(report: Report, isPickup: boolean): string {
  switch (report.kind) {
    case 'check': return 'Load list'
    case 'count': return 'Counted pieces'
    case 'loaded': return 'Loaded'
    case 'leave': return 'On the way'
    case 'arrive': return 'Arrived'
    case 'work_done': return isPickup ? 'Counted and loaded' : 'Set up'
    case 'sign': return `Signed by ${report.name ?? ''}`
    case 'nobody': return 'Nobody was there'
    case 'problem': return PROBLEMS.find(([code]) => code === report.problem)?.[1] ?? 'Something is wrong'
    case 'photo': return 'Photo'
  }
}

export const GROUND: Record<string, string> = {
  grass: 'Grass. The tent stands on stakes.', gravel: 'Gravel. Take the long stakes.', asphalt: 'Asphalt. Weights instead of stakes.', concrete: 'Concrete. Weights instead of stakes.',
}
