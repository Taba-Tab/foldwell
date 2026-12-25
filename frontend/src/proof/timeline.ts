/** The requests of one run, drawn to the scale of time. A row is a person, a bar is a request: solid when it came true, hollow when it was refused. */

import type { Lane } from '@/api/proof'

import { el, shape } from './dom'

const CROWD = 8
const STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000]
const FONT = '14px "Hanken Grotesk Variable", sans-serif'
const GAP = 8

export const milliseconds = (value: number) => `${Math.round(value).toLocaleString('en-US')} ms`

/** Round times for the scale, at most `most` of them. */
export function ticks(end: number, most: number): number[] {
  const step = STEPS.find((size) => end / size <= most) ?? Math.ceil(end / most / 10_000) * 10_000
  return Array.from({ length: Math.floor(end / step) + 1 }, (_, i) => i * step)
}

export interface Row { who: string; lanes: Lane[] }

/** Requests of the same person stand on one row. */
export function rowsOf(lanes: Lane[]): Row[] {
  const rows = new Map<string, Row>()
  for (const lane of lanes) {
    const row = rows.get(lane.who) ?? { who: lane.who, lanes: [] }
    row.lanes.push(lane)
    rows.set(lane.who, row)
  }
  return [...rows.values()]
}

/** Where the words of a bar find room: behind it, inside, or before it. Null when they fit nowhere. The table below has them anyway. */
export function place(words: number, bar: { x: number; width: number }, left: number, right: number, isThin = false): { x: number; anchor: 'start' | 'end'; inside: boolean } | null {
  const end = bar.x + bar.width
  if (end + GAP + words <= right) return { x: end + GAP, anchor: 'start', inside: false }
  if (words + 2 * GAP <= bar.width && !isThin) return { x: end - GAP, anchor: 'end', inside: true }
  if (bar.x - GAP - words >= left) return { x: bar.x - GAP, anchor: 'end', inside: false }
  return null
}

let ruler: CanvasRenderingContext2D | null | undefined
function widthOf(words: string): number {
  ruler ??= document.createElement('canvas').getContext('2d')
  if (!ruler) return words.length * 7.4
  ruler.font = `620 ${FONT}`
  return ruler.measureText(words).width
}

export function timeline(lanes: Lane[], label: string): HTMLElement {
  const rows = rowsOf(lanes)
  const isCrowd = rows.length > CROWD
  const end = Math.max(...lanes.map((lane) => lane.end), 1)
  const box = el('div', 'timeline-plot')
  const tip = el('p', 'timeline-tip')
  tip.hidden = true
  box.append(tip)
  let known = 0

  function paint(width: number): void {
    const isNarrow = width < 560 && !isCrowd
    const pitch = isCrowd ? 12 : isNarrow ? 42 : 32
    const thick = isCrowd ? 7 : 14
    const left = isCrowd || isNarrow ? 0 : Math.max(...rows.map((row) => widthOf(row.who))) + 18
    const height = rows.length * pitch + 34
    const right = width - 1
    const scale = (right - left - (isCrowd ? 0 : Math.min(120, width * 0.2))) / end
    const svg = shape('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': label })
    const floor = rows.length * pitch + 4

    for (const time of ticks(end, width < 560 ? 4 : 8)) {
      const x = left + time * scale
      svg.append(
        shape('line', { class: 'grid', x1: x, x2: x, y1: 0, y2: floor }),
        shape('line', { class: 'stroke', x1: x - 4, x2: x + 4, y1: floor + 4, y2: floor - 4 }),
        shape('text', { class: 'time', x, y: floor + 21, 'text-anchor': time ? 'middle' : 'start' }, time ? time.toLocaleString('en-US') : '0 ms'),
      )
    }
    svg.append(shape('line', { class: 'floor', x1: left, x2: left + end * scale, y1: floor, y2: floor }))

    rows.forEach((row, i) => {
      const middle = i * pitch + (isNarrow ? 29 : pitch / 2)
      if (!isCrowd) svg.append(shape('text', { class: 'who', x: 0, y: isNarrow ? middle - 13 : middle + 5 }, row.who))
      row.lanes.forEach((lane, j) => {
        const bar = { x: left + lane.start * scale, width: Math.max(2, (lane.end - lane.start) * scale) }
        // What the others do afterwards is only a thin line, so the booking itself stays the strongest part of the drawing.
        const height = isCrowd && lane.tone === 'work' ? 2 : thick
        svg.append(shape('rect', { class: `bar is-${lane.tone}`, x: bar.x, y: middle - height / 2, width: bar.width, height }))
        // In a crowd only the one who got it has words of its own. The legend speaks for all others.
        if (isCrowd && lane.tone !== 'won' && lane.tone !== 'wrong') return
        const next = row.lanes[j + 1]
        for (const words of isCrowd ? [`${lane.who} ${lane.words}`, lane.who] : [lane.words]) {
          const found = place(widthOf(words), bar, left, next ? left + next.start * scale : right, isCrowd)
          if (!found) continue
          svg.append(shape('text', { class: `words${found.inside ? ` in-${lane.tone}` : ''}`, x: found.x, y: middle + 5, 'text-anchor': found.anchor }, words))
          break
        }
      })
    })

    svg.addEventListener('pointermove', (event) => {
      const at = svg.getBoundingClientRect()
      const row = rows[Math.floor((event.clientY - at.top) / pitch)]
      const time = (event.clientX - at.left - left) / scale
      const lane = row?.lanes.reduce((best, other) => (distance(other, time) < distance(best, time) ? other : best))
      tip.hidden = !lane
      if (!lane) return
      tip.replaceChildren(el('b', '', milliseconds(lane.end - lane.start)), ` ${lane.who}, ${lane.words}`)
      tip.style.left = `${Math.max(0, Math.min(event.clientX - at.left + 14, width - tip.offsetWidth))}px`
      tip.style.top = `${event.clientY - at.top + 16}px`
    })
    svg.addEventListener('pointerleave', () => { tip.hidden = true })
    box.querySelector('svg')?.remove()
    box.prepend(svg)
  }

  new ResizeObserver(([entry]) => {
    const width = Math.floor(entry!.contentRect.width)
    // One frame later: a new drawing changes the size of the box, and the observer must not run into itself.
    if (width && width !== known) requestAnimationFrame(() => { if (width !== known) paint(known = width) })
  }).observe(box)
  return el('figure', 'timeline', ...(isCrowd ? [legend(lanes, rows.length)] : []), box, asTable(lanes))
}

const distance = (lane: Lane, time: number) => Math.max(lane.start - time, time - lane.end, 0)

function legend(lanes: Lane[], people: number): HTMLElement {
  const kinds = new Map<string, { lane: Lane; count: number }>()
  for (const lane of lanes) kinds.set(lane.words, { lane, count: (kinds.get(lane.words)?.count ?? 0) + 1 })
  return el('figcaption', '',
    el('span', '', `One line for each of the ${people}:`),
    ...[...kinds.values()].map(({ lane, count }) => el('span', `key is-${lane.tone}`, `${lane.words} (${count})`)))
}

/** The same numbers for everybody who cannot see the drawing or wants to read them exactly. */
function asTable(lanes: Lane[]): HTMLElement {
  const head = el('tr', '', ...['Who', 'What happened', 'From', 'To'].map((name) => el('th', '', name)))
  const lines = lanes.map((lane) => el('tr', '', el('td', '', lane.who), el('td', '', lane.words), el('td', '', milliseconds(lane.start)), el('td', '', milliseconds(lane.end))))
  return el('details', '', el('summary', '', 'Every request as a table'), el('table', 'numbers', el('thead', '', head), el('tbody', '', ...lines)))
}
