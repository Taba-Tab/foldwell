/** The paper with the result of one run: verdict, drawing, what was sent and what the app did, and what must be beside what is. */

import type { Count, Run, Step } from '@/api/proof'

import { el } from './dom'
import { milliseconds, timeline } from './timeline'

const mark = (isGood: boolean, words: string) => el('span', `state${isGood ? '' : ' state-act'}`, words)
const clock = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Los_Angeles', hour: 'numeric', minute: '2-digit', second: '2-digit' })

function cell(name: string, value: Node | string): HTMLElement {
  return el('div', 'cell', el('dt', '', name), el('dd', '', value))
}

function step({ at, side, text }: Step): HTMLElement {
  return el('li', `is-${side}`, el('span', 'run-time numbers', milliseconds(at)), el('b', '', side === 'sent' ? 'Sent' : 'App'), el('span', '', text))
}

function count({ what, wanted, got, ok }: Count): HTMLElement {
  return el('tr', '', el('th', '', what), el('td', '', wanted), el('td', '', mark(ok, got)))
}

function letter({ title, subject, text }: NonNullable<Run['letter']>): HTMLElement {
  const words = text.split('\n\n').map((part) => el('p', '', part))
  return el('section', 'run-letter', el('h3', '', title), el('blockquote', '', ...(subject ? [el('p', 'run-subject', subject)] : []), ...words))
}

export function sheet(run: Run): HTMLElement {
  const { runs, held } = run.record
  const head = el('dl', 'run-block',
    cell('Result', mark(run.ok, run.ok ? 'It held' : 'It broke')),
    cell('The attack took', milliseconds(run.milliseconds)),
    cell('Preparation took', milliseconds(run.prepared)),
    cell('On this server', `held ${held.toLocaleString('en-US')} of ${runs.toLocaleString('en-US')}`),
    cell('San Diego time', clock.format(new Date(run.at)).toLowerCase()),
  )
  const table = el('table', 'run-counts',
    el('thead', '', el('tr', '', el('td'), el('th', '', 'Must be'), el('th', '', 'Is'))),
    el('tbody', '', ...run.counts.map(count)),
  )
  const drawing = run.lanes.length ? [timeline(run.lanes, `${run.lanes.length} requests on a scale of time. The table below lists all of them.`)] : []
  return el('div', `run${run.ok ? '' : ' is-broken'}`,
    head,
    el('p', 'run-before', run.before),
    ...drawing,
    el('ol', 'run-steps', ...run.steps.map(step)),
    table,
    ...(run.letter ? [letter(run.letter)] : []),
  )
}
