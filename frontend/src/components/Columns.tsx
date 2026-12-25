/**
 * Money as columns, side by side for every month, on one axis.
 *
 * Built from HTML and not from SVG, so that its words keep their size on a phone. The numbers appear for a pointer, for a
 * finger and for the arrow keys, and a screen reader finds them all as a list.
 */

import { type KeyboardEvent, useState } from 'react'

import { dollars } from '@/api/plans'

import { niceTicks } from './ticks'

const SHORT = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', notation: 'compact', maximumFractionDigits: 1 })

export interface Series { name: string; values: number[] }
interface Group { key: string; name: string; short: string; below: string; note: string }

export function Columns({ label, groups, series }: { label: string; groups: Group[]; series: Series[] }) {
  const [active, setActive] = useState<number | null>(null)
  const all = series.flatMap((one) => one.values)
  const ticks = niceTicks(Math.min(...all), Math.max(...all))
  const [bottom, top] = [ticks[0]!, ticks.at(-1)!]
  const share = (value: number) => (value / (top - bottom)) * 100
  const last = groups.length - 1
  const words = (index: number) => `${groups[index]!.name}: ${series.map((one) => `${one.name.toLowerCase()} ${dollars(one.values[index]!)}`).join(', ')}. ${groups[index]!.note}.`

  function move(event: KeyboardEvent): void {
    const now = active ?? last
    const next = { ArrowLeft: Math.max(0, now - 1), ArrowRight: Math.min(last, now + 1), Home: 0, End: last }[event.key]
    if (next !== undefined) { event.preventDefault(); setActive(next) }
  }
  return (
    <figure className="columns">
      <figcaption className="columns-legend">{series.map((one, index) => <span key={one.name}><i className={`series-${index + 1}`} />{one.name}</span>)}</figcaption>
      <div
        className="columns-plot" role="group" tabIndex={0} aria-label={`${label}. The arrow keys go from month to month.`}
        onKeyDown={move} onFocus={() => setActive(active ?? last)} onBlur={() => setActive(null)}
        onPointerLeave={(event) => { if (event.pointerType === 'mouse') setActive(null) }}
      >
        {ticks.map((tick) => <p key={tick} aria-hidden="true" className={tick === 0 ? 'columns-line is-zero' : 'columns-line'} style={{ bottom: `${share(tick - bottom)}%` }}>{SHORT.format(tick).replace('-', '−')}</p>)}
        <ol style={{ gridTemplateColumns: `repeat(${groups.length}, minmax(0, 1fr))` }}>
          {groups.map((group, index) => (
            <li key={group.key} className={index === active ? 'is-active' : undefined} onPointerMove={() => setActive(index)} onPointerDown={() => setActive(index)}>
              <span className="hidden">{words(index)}</span>
              {series.map((one, number) => {
                const value = one.values[index]!
                return <span key={one.name} className="columns-bar" aria-hidden="true"><i className={`series-${number + 1}`} style={{ bottom: `${share(Math.min(0, value) - bottom)}%`, height: `${share(Math.abs(value))}%` }} /></span>
              })}
              <b aria-hidden="true">{group.short}<small>{group.below}</small></b>
            </li>
          ))}
        </ol>
        {active !== null && <Tip at={((active + 0.5) / groups.length) * 100} group={groups[active]!} rows={series.map((one) => [one.name, one.values[active]!])} />}
      </div>
      <p className="hidden" aria-live="polite">{active === null ? '' : words(active)}</p>
    </figure>
  )
}

/** Stands above its month and never leaves the chart: the further to the right, the more of it stands to the left. */
const Tip = ({ at, group, rows }: { at: number; group: Group; rows: [string, number][] }) => (
  <div className="columns-tip" aria-hidden="true" style={{ left: `${at}%`, translate: `-${at}% 0` }}>
    <p>{group.name}</p>
    {rows.map(([name, value], index) => <p key={name}><i className={`series-${index + 1}`} /><b>{dollars(value)}</b> {name.toLowerCase()}</p>)}
    <p className="fine">{group.note}</p>
  </div>
)
