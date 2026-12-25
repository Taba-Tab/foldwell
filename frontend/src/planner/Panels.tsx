/** The paper beside the drawing: versions, pieces, prices and the details of the event. */

import { type FormEvent, useEffect, useMemo, useRef, useState } from 'react'

import { type Answers, type Version, roundDollars } from '@/api/plans'
import { PlanDrawing } from '@/components/PlanDrawing'
import { pieceName } from '@/plan/names'
import type { Cover, Ground, Models, Options, Piece, Seating, SentPiece, Style } from '@/plan/types'

import { type CatalogItem, type Knob, kitsFor, knobsOf } from './kits'

// -------------------------------------------------------------- three versions

const STYLES: Record<Style, { name: string; text: string }> = {
  simple: { name: 'Simple', text: 'Closer together' },
  classic: { name: 'Classic', text: 'Room to walk' },
  full: { name: 'Full', text: 'Stage, sofas, light' },
}

/** A version that was changed by hand shows the drawing and the price of now. */
export function Versions({ versions, chosen, changed, onChoose }: { versions: Version[]; chosen: Style; changed: { pieces: SentPiece[]; total: string } | null; onChoose: (style: Style) => void }) {
  return (
    <fieldset className="versions">
      <legend className="hidden">Three versions of this event</legend>
      {versions.map((version) => {
        const isChosen = version.style === chosen
        const now = isChosen ? changed : null
        return (
          <label key={version.style} className={isChosen ? 'is-chosen' : ''}>
            <input type="radio" name="style" checked={isChosen} onChange={() => onChoose(version.style)} onClick={() => { if (now) onChoose(version.style) }} />
            <span className="version-sheet"><PlanDrawing pieces={now?.pieces ?? version.pieces} /></span>
            <span className="version-name">{STYLES[version.style].name}</span>
            <span className="numbers">{roundDollars(now?.total ?? version.total)}</span>
            <span className="fine">{now ? 'Changed by hand' : STYLES[version.style].text}</span>
          </label>
        )
      })}
    </fieldset>
  )
}

// -------------------------------------------------------------- pieces

interface PiecesProps {
  pieces: Piece[]
  chosen: string | null
  items: Map<string, CatalogItem>
  marked: ReadonlySet<string>
  onChoose: (id: string) => void
  onAddLike: (piece: Piece) => void
  onRemove: (id: string) => void
}

/** Equal pieces share one line. Each single one can be chosen by its number, and a piece that is alone by its name. */
export function PieceList({ pieces, chosen, items, marked, onChoose, onAddLike, onRemove }: PiecesProps) {
  const groups = useMemo(() => {
    const found = new Map<string, Piece[]>()
    for (const piece of pieces) {
      const name = pieceName(piece, items)
      found.set(name, [...(found.get(name) ?? []), piece])
    }
    return [...found]
  }, [pieces, items])
  return (
    <ul className="piece-list">
      {groups.map(([name, same]) => (
        <li key={name}>
          <div className="piece-line">
            {same.length === 1
              ? <button type="button" className={`piece-name${marked.has(same[0]!.id) ? ' is-marked' : ''}`} aria-pressed={same[0]!.id === chosen} aria-label={`Show ${name}`} onClick={() => onChoose(same[0]!.id)}>{name}</button>
              : <span>{name}</span>}
            <span className="piece-count">
              <button type="button" className="step" aria-label={`Remove one: ${name}`} onClick={() => onRemove(same.at(-1)!.id)}>−</button>
              <b className="numbers">{same.length}</b>
              <button type="button" className="step" aria-label={`Add one more: ${name}`} onClick={() => onAddLike(same.at(-1)!)}>+</button>
            </span>
          </div>
          {same.length > 1 && (
            <div className="piece-numbers">
              {same.map((piece, i) => (
                <button key={piece.id} type="button" aria-pressed={piece.id === chosen} className={marked.has(piece.id) ? 'is-marked' : ''} aria-label={`Show ${name}, number ${i + 1}`} onClick={() => onChoose(piece.id)}>
                  {i + 1}
                </button>
              ))}
            </div>
          )}
        </li>
      ))}
    </ul>
  )
}

interface ChosenProps {
  piece: Piece
  items: Map<string, CatalogItem>
  name: string
  alone: boolean
  onAlone: (alone: boolean) => void
  onChange: (field: Knob['field'], value: string | number) => void
  onMove: (dx: number, dy: number) => void
  onTurn: (by: number) => void
  onCopy: () => void
  onRemove: () => void
  onClose: () => void
}

/** Everything about the chosen piece, also for people who cannot drag. */
export function ChosenPiece({ piece, items, name, alone, onAlone, onChange, onMove, onTurn, onCopy, onRemove, onClose }: ChosenProps) {
  const card = useRef<HTMLElement>(null)
  // The card is the first thing in the panel. After another choice in the drawing it has to be in sight again.
  useEffect(() => { card.current?.parentElement?.scrollTo(0, 0) }, [piece.id])
  return (
    <section ref={card} className="chosen" aria-label="Chosen piece">
      <header>
        <h2>{name}</h2>
        <button type="button" className="close" aria-label="Done with this piece" onClick={onClose}>×</button>
      </header>
      <div className="chosen-tools">
        <div className="arrows" role="group" aria-label="Move by 1 foot">
          <button type="button" aria-label="To the left" onClick={() => onMove(-1, 0)}>←</button>
          <button type="button" aria-label="To the back" onClick={() => onMove(0, -1)}>↑</button>
          <button type="button" aria-label="To the front" onClick={() => onMove(0, 1)}>↓</button>
          <button type="button" aria-label="To the right" onClick={() => onMove(1, 0)}>→</button>
        </div>
        <button type="button" onClick={() => onTurn(15)}>Turn 15°</button>
        <button type="button" onClick={() => onTurn(90)}>Turn 90°</button>
        <button type="button" onClick={onCopy}>Copy</button>
        <button type="button" onClick={onRemove}>Remove</button>
      </div>
      <div className="knobs">
        {knobsOf(piece, items).map((knob) => (knob.kind === 'number' ? (
          <div key={knob.field} className="knob" role="group" aria-label={knob.label}>
            <span>{knob.label}</span>
            <span className="piece-count">
              <button type="button" className="step" aria-label={`Less: ${knob.label}`} disabled={piece[knob.field] <= knob.least} onClick={() => onChange(knob.field, Math.max(knob.least, piece[knob.field] - (knob.step ?? 1)))}>−</button>
              <b className="numbers">{knob.unit ? knob.unit(piece[knob.field]) : piece[knob.field]}</b>
              <button type="button" className="step" aria-label={`More: ${knob.label}`} disabled={piece[knob.field] >= knob.most} onClick={() => onChange(knob.field, Math.min(knob.most, piece[knob.field] + (knob.step ?? 1)))}>+</button>
            </span>
          </div>
        ) : (
          <label key={knob.field} className="knob">
            <span>{knob.label}</span>
            <select value={piece[knob.field]} onChange={(event) => onChange(knob.field, event.target.value)}>
              {knob.options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
            </select>
          </label>
        )))}
        {(piece.kind === 'tent' || piece.kind === 'light-frame') && (
          <label className="check"><input type="checkbox" checked={!alone} onChange={(event) => onAlone(!event.target.checked)} /> Take along what stands inside</label>
        )}
      </div>
    </section>
  )
}

export function AddPiece({ pieces, items, models, onAdd }: { pieces: Piece[]; items: Map<string, CatalogItem>; models: Models; onAdd: (shape: Partial<Piece> & Pick<Piece, 'kind'>, name: string) => void }) {
  const kits = useMemo(() => (items.size ? kitsFor(pieces, items) : []), [pieces, items])
  return (
    <div className="kits">
      {kits.map((group) => (
        <section key={group.name}>
          <h3>{group.name}</h3>
          <ul>
            {group.kits.map((kit) => (
              <li key={kit.name}>
                <button type="button" onClick={() => onAdd(kit.shape, kit.name)}>
                  <span className="kit-sheet"><PlanDrawing pieces={[{ ...kit.shape, id: 'x', x: 0, y: 0 }]} models={models} edge={0.8} /></span>
                  <span>{kit.name}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

// -------------------------------------------------------------- the event

const COVERS: Record<Cover, string> = { tent: 'In a tent', sky: 'Under the open sky', hall: 'Inside a hall' }
const SEATINGS: Record<Seating | '', string> = { '': 'As usual for this event', round: 'Round tables', long: 'Long tables', rows: 'Chairs in rows', standing: 'Standing, with high tables' }
const GROUNDS: Record<Ground, string> = { grass: 'Grass', gravel: 'Gravel', asphalt: 'Asphalt', concrete: 'Concrete' }
const OPTIONS: [keyof Options, string, string][] = [
  ['set_up_furniture', 'We set up tables and chairs', 'Tents, floors and stages are always set up by us.'],
  ['exact_window', 'Delivery at an exact hour', 'Otherwise we come in the morning or in the afternoon.'],
  ['late_pickup', 'Pickup after 10 pm', 'The same night, when the last guest has left.'],
  ['waiver', 'Damage waiver', 'Covers repairs of things that break by accident. Not what is lost.'],
]

const shift = (day: string, by: number) => new Date(Date.parse(`${day}T00:00:00Z`) + by * 86_400_000).toISOString().slice(0, 10)

interface EventProps { answers: Answers; delivery: string; pickup: string; onAnswer: (changes: Partial<Answers>) => void }

export function EventDetails({ answers, delivery, pickup, onAnswer }: EventProps) {
  const [yard, setYard] = useState({ width: String(answers.yard?.width ?? ''), depth: String(answers.yard?.depth ?? '') })
  function sendYard(event: FormEvent): void {
    event.preventDefault()
    const [width, depth] = [Number(yard.width), Number(yard.depth)]
    onAnswer({ yard: width && depth ? { width, depth } : null })
  }
  const day = answers.event_date
  return (
    <div className="event-details">
      <label className="field"><span>Where</span>
        <select value={answers.cover} onChange={(event) => onAnswer({ cover: event.target.value as Cover })}>{Object.entries(COVERS).map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select>
      </label>
      <label className="field"><span>Seats</span>
        <select value={answers.seating ?? ''} onChange={(event) => onAnswer({ seating: (event.target.value || null) as Seating | null })}>{Object.entries(SEATINGS).map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select>
      </label>
      <label className="field"><span>Ground</span>
        <select value={answers.ground} onChange={(event) => onAnswer({ ground: event.target.value as Ground })}>{Object.entries(GROUNDS).map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select>
        <small>On asphalt and concrete, a tent stands on weights.</small>
      </label>
      <form className="yard-form" onSubmit={sendYard}>
        <fieldset>
          <legend>Size of your yard, if you know it</legend>
          <label><span className="hidden">Width in feet</span><input type="number" min="10" max="1000" placeholder="Width" value={yard.width} onChange={(event) => setYard({ ...yard, width: event.target.value })} /></label>
          <span aria-hidden="true">×</span>
          <label><span className="hidden">Depth in feet</span><input type="number" min="10" max="1000" placeholder="Depth" value={yard.depth} onChange={(event) => setYard({ ...yard, depth: event.target.value })} /></label>
          <span>ft</span>
          <button className="small-button">Draw the edge</button>
        </fieldset>
      </form>
      <div className="two-fields">
        <label className="field"><span>We deliver on</span>
          <input type="date" min={shift(day, -20)} max={day} value={delivery} onChange={(event) => event.target.value && onAnswer({ delivery_day: event.target.value })} />
        </label>
        <label className="field"><span>We pick up on</span>
          <input type="date" min={day} max={shift(day, 20)} value={pickup} onChange={(event) => event.target.value && onAnswer({ pickup_day: event.target.value })} />
        </label>
      </div>
      <fieldset className="checks">
        <legend>Extras</legend>
        {OPTIONS.map(([name, title, text]) => (
          <label key={name} className="check">
            <input type="checkbox" checked={answers.options[name]} onChange={(event) => onAnswer({ options: { ...answers.options, [name]: event.target.checked } })} />
            <span><b>{title}</b><small>{text}</small></span>
          </label>
        ))}
      </fieldset>
    </div>
  )
}
