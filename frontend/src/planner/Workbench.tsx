/** Drawing, tools and lists. The planner of the website, the change request in the portal and the office all use this one table. */

import './planner.css'

import { type CSSProperties, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'

import type { Answers } from '@/api/plans'
import type { Mode } from '@/components/hooks'
import { yardOf } from '@/components/PlanDrawing'
import { PriceTable } from '@/components/PriceTable'
import { pieceName } from '@/plan/names'
import { bounds, extent } from '@/plan/parts'
import { type Piece, dressed } from '@/plan/types'

import { Model } from './Model'
import { AddPiece, ChosenPiece, EventDetails, PieceList, Versions } from './Panels'
import { Sheet } from './Sheet'
import { together } from './geometry'
import { type CatalogGroup, adjust, freePlace, makePiece, newId } from './kits'
import type { Plan, Point } from './usePlan'

interface Props {
  plan: Plan
  groups: CatalogGroup[]
  mode: Mode
  isNarrow: boolean
  onAnswer: (changes: Partial<Answers>) => void
  heading: ReactNode
  /** The title block with its button, always in sight */
  block: ReactNode
  under?: ReactNode
  messages?: ReactNode
  /** Below the drawing, where a wide answer has room */
  strip?: ReactNode
  /** One more list in front of the usual four. It stays in place while another one is open, so nothing that was typed is lost. */
  first?: { name: string; content: ReactNode }
  children?: ReactNode
}

type Tab = 'first' | 'pieces' | 'add' | 'price' | 'event'
const TABS: [Tab, string][] = [['pieces', 'Pieces'], ['add', 'Add'], ['price', 'Price'], ['event', 'Event']]

export function Workbench({ plan, groups, mode, isNarrow, onAnswer, heading, block, under, messages, strip, first, children }: Props) {
  const { pieces, view, document: sheet, change } = plan
  const [chosen, setChosen] = useState<string | null>(null)
  const [alone, setAlone] = useState(false)
  const [tab, setTab] = useState<Tab>(first ? 'first' : 'pieces')
  const tabs: [Tab, string][] = first ? [['first', first.name], ...TABS] : TABS
  const [look, setLook] = useState<'plan' | 'model'>('plan')
  const [hasModel, setHasModel] = useState(true)
  const [said, setSaid] = useState('')
  const [frozen, setFrozen] = useState<Point>(null)
  const side = useRef<HTMLDivElement>(null)

  const items = useMemo(() => new Map(groups.flatMap((group) => group.items).map((item) => [item.code, item])), [groups])
  // An item that was added a moment ago is not in the document of the server yet, so the catalog helps out.
  const models = useMemo(() => ({ ...sheet.models, ...Object.fromEntries([...items.values()].filter((item) => item.model).map((item) => [item.code, item.model])) }), [items, sheet.models])
  const drawn = useMemo(() => dressed(pieces, models), [pieces, models])
  const yard = useMemo(() => yardOf(sheet), [sheet])
  const nameOf = useCallback((piece: Piece) => pieceName(pieces.find((one) => one.id === piece.id) ?? piece, items), [items, pieces])
  const marked = useMemo(() => new Set(view.problems.flatMap((problem) => problem.pieces)), [view.problems])
  const piece = pieces.find((one) => one.id === chosen)
  const say = useCallback((text: string) => setSaid((old) => (old === text ? `${text} ` : text)), [])

  // -------------------------------------------------------------- what the hands do

  const move = useCallback((ids: string[], dx: number, dy: number, key: string) => {
    const moved = pieces.map((one) => (ids.includes(one.id) ? { ...one, x: one.x + dx, y: one.y + dy } : one))
    const first = moved.find((one) => one.id === ids[0])
    change(moved, first ? { x: first.x, y: first.y } : null, key)
  }, [change, pieces])

  const update = useCallback((id: string, next: (one: Piece) => Piece, key = '') => {
    const old = pieces.find((one) => one.id === id)
    if (old) change(pieces.map((one) => (one.id === id ? next(one) : one)), { x: old.x, y: old.y }, key)
  }, [change, pieces])

  const turn = useCallback((by: number) => {
    if (piece) update(piece.id, (one) => ({ ...one, turn: (one.turn + by + 360) % 360 }), `turn ${piece.id}`)
  }, [piece, update])

  const put = useCallback((fresh: Piece, x: number, y: number) => {
    const place = freePlace(dressed([fresh], models)[0]!, drawn, x, y)
    const placed = { ...fresh, x: place.x, y: place.y }
    change([...pieces, placed], place)
    setChosen(placed.id)
    say(`${nameOf(placed)} added.`)
  }, [change, drawn, models, nameOf, pieces, say])

  const copy = useCallback((like: Piece) => {
    const [left, , right] = bounds(dressed([like], models)[0]!)
    put({ ...like, id: newId(like.kind, pieces) }, like.x + (right - left) + 2, like.y)
  }, [models, pieces, put])

  const remove = useCallback((id: string) => {
    const old = pieces.find((one) => one.id === id)
    if (!old) return
    change(pieces.filter((one) => one.id !== id), { x: old.x, y: old.y })
    if (chosen === id) setChosen(null)
    say(`${nameOf(old)} removed.`)
  }, [change, chosen, nameOf, pieces, say])

  useEffect(() => {
    const keys = (event: globalThis.KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || (event.target as Element).closest('input, select, textarea')) return
      const name = event.key.toLowerCase()
      const step = name === 'y' || (name === 'z' && event.shiftKey) ? plan.redo : name === 'z' ? plan.undo : undefined
      if (step === undefined) return
      event.preventDefault()
      step?.()
    }
    addEventListener('keydown', keys)
    return () => removeEventListener('keydown', keys)
  }, [plan.redo, plan.undo])

  // A new drawing may not contain the chosen piece any more.
  useEffect(() => { if (chosen && !pieces.some((one) => one.id === chosen)) setChosen(null) }, [chosen, pieces])

  // Changes are told politely, after the server has answered.
  const total = view.price.total
  useEffect(() => { if (plan.isChanged && !plan.isWaiting) say(`${view.words} ${total} dollars. ${view.availability.message}`) }, [total, view, plan.isWaiting])

  const [left, top, right, bottom] = useMemo(() => extent(drawn), [drawn])
  const showsPanel = Boolean(piece)

  return (
    <section className={`workbench${isNarrow ? ' is-narrow' : ''}`}>
      <div className="bench">
        <div className="bench-top">
          {heading}
          <div className="tools">
            <div className="switch" role="group" aria-label="View">
              <button type="button" aria-pressed={look === 'plan'} onClick={() => setLook('plan')}>Plan</button>
              <button type="button" aria-pressed={look === 'model'} onClick={() => { setFrozen(null); setLook('model') }}>Paper model</button>
            </div>
            <div className="switch" role="group" aria-label="Steps">
              <button type="button" disabled={!plan.undo} onClick={() => plan.undo?.()}>Undo</button>
              <button type="button" disabled={!plan.redo} onClick={() => plan.redo?.()}>Redo</button>
            </div>
            <span className={`bench-wait${plan.isWaiting ? ' is-on' : ''}`} aria-hidden="true">Checking price and stock</span>
          </div>
        </div>
        <div className="bench-view" data-look={look} style={{ '--shape': (right - left + 14) / (bottom - top + 14) } as CSSProperties}>
          {look === 'plan' ? (
            <Sheet
              pieces={drawn} yard={yard} chosen={chosen} marked={marked} alone={alone} nameOf={nameOf} label={`Plan from above. ${view.words}`} say={say}
              onChoose={(id) => { setChosen(id); if (id) setTab('pieces') }} onMove={move} onTurn={turn} onCopy={() => piece && copy(piece)} onRemove={() => piece && remove(piece.id)}
            />
          ) : hasModel ? (
            <Model pieces={drawn} ground={sheet.answers.ground} near={plan.near ?? frozen} yard={yard} mode={mode} onFail={() => setHasModel(false)} />
          ) : (
            <div className="no-model">
              <img src={`/pictures/first/${mode}-laptop.webp`} alt="Paper model of a garden wedding" />
              <p>This browser cannot show the paper model of your plan. The plan from above can do everything, and price and stock are the same.</p>
              <button type="button" className="button button-second" onClick={() => setLook('plan')}>Back to the plan</button>
            </div>
          )}
        </div>
        {strip}
        <Problems plan={plan} onShow={(id) => { setLook('plan'); setChosen(id) }} onFix={(id, x, y) => {
          const old = pieces.find((one) => one.id === id)!
          move(together(old, pieces, alone), x - old.x, y - old.y, '')
          say(`${nameOf(old)} moved to a better place.`)
        }} />
      </div>
      <div className="bench-side" ref={side}>
        {messages && <div className="bench-messages">{messages}</div>}
        {view.versions.length + plan.versions.length > 0 && <Versions versions={plan.versions} chosen={plan.answers.style} changed={sheet.touched ? { pieces: drawn, total } : null} onChoose={(style) => onAnswer({ style })} />}
        <div className="tabs" role="tablist" aria-label="Lists">
          {tabs.map(([name, text]) => (
            <button key={name} type="button" role="tab" id={`tab-${name}`} aria-selected={tab === name} aria-controls={name === 'first' ? 'first-panel' : 'tab-panel'} tabIndex={tab === name ? 0 : -1} onClick={() => setTab(name)} onKeyDown={(event) => {
              const by = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
              if (!by) return
              const next = tabs[(tabs.findIndex(([one]) => one === name) + by + tabs.length) % tabs.length]![0]
              setTab(next)
              document.getElementById(`tab-${next}`)?.focus()
            }}>{text}</button>
          ))}
        </div>
        {first && <div className="tab-panel" id="first-panel" role="tabpanel" aria-labelledby="tab-first" tabIndex={-1} hidden={tab !== 'first'}>{first.content}</div>}
        <div className="tab-panel" id="tab-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={-1} hidden={tab === 'first'}>
          {tab === 'pieces' && (
            <>
              {showsPanel && piece && (
                <ChosenPiece
                  piece={piece} items={items} name={nameOf(piece)} alone={alone} onAlone={setAlone} onChange={(field, value) => update(piece.id, (one) => adjust(one, field, value), `${field} ${piece.id}`)}
                  onMove={(dx, dy) => move(together(piece, pieces, alone), dx, dy, `buttons ${piece.id}`)} onTurn={turn} onCopy={() => copy(piece)} onRemove={() => remove(piece.id)} onClose={() => setChosen(null)}
                />
              )}
              <PieceList pieces={pieces} chosen={chosen} items={items} marked={marked} onChoose={setChosen} onAddLike={copy} onRemove={remove} />
            </>
          )}
          {tab === 'add' && <AddPiece pieces={pieces} items={items} models={models} onAdd={(shape) => put(makePiece(shape, pieces), (left + right) / 2, shape.kind === 'tent' ? bottom + 20 : (top + bottom) / 2)} />}
          {tab === 'price' && <PriceTable price={view.price} />}
          {tab === 'event' && <EventDetails answers={plan.answers} delivery={view.delivery_day} pickup={view.pickup_day} onAnswer={onAnswer} />}
        </div>
        {under}
        <div className="bench-block">{block}</div>
      </div>
      <p className="hidden" role="status">{said}</p>
      {children}
    </section>
  )
}

function Problems({ plan, onShow, onFix }: { plan: Plan; onShow: (id: string) => void; onFix: (id: string, x: number, y: number) => void }) {
  const { problems } = plan.view
  const [isOpen, setOpen] = useState(false)
  if (!problems.length) return null
  const shown = isOpen ? problems : problems.slice(0, 2)
  return (
    <section className="problems" aria-label="What does not fit yet">
      <ul>
        {shown.map((problem) => (
          <li key={problem.message + problem.pieces.join()} className={`is-${problem.level}`}>
            <span>{problem.message}</span>
            {problem.pieces[0] && <button type="button" onClick={() => onShow(problem.pieces[0]!)}>Show it</button>}
            {problem.fix && <button type="button" onClick={() => onFix(problem.pieces[0]!, problem.fix![0], problem.fix![1])}>Correct it</button>}
          </li>
        ))}
      </ul>
      {problems.length > 2 && <button type="button" className="more" onClick={() => setOpen(!isOpen)}>{isOpen ? 'Show fewer' : `${problems.length - 2} more`}</button>}
    </section>
  )
}
