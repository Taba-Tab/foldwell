/** What the server tells the office. The same names as in backend/app/services. */

import type { PlanView } from './plans'
import type { ChangeFacts, CountFacts, DamageFacts, DocumentFacts, Message, Money, OrderFacts, PhotoFacts, Place, PlanFacts, Refund, StepFacts } from './orders'

export interface Person { id: number; name: string }
export interface StopCard {
  id: number; order_id: number; number: number; title: string; kind: 'delivery' | 'pickup'; day: string; window: [number, number]; is_exact: boolean; place: string
  customer: string; guests: number; state: string; state_words: string; order_state: string; volume: number; weight: number; pieces: number; trip_id: number | null
  position: number; late_pickup: boolean; can_move: boolean; arrive: number | null; leave: number | null; is_late: boolean
}
export interface Warning { code: string; text: string; stop_id: number | null }
export interface Trip { id: number; truck_id: number; day: string; start: number; leaves_at: number; ends_at: number; work: number; volume: number; weight: number; stops: StopCard[]; crew: Person[]; warnings: Warning[] }
export interface Truck { id: number; name: string; volume: number; weight: number }
export interface Board { first: string; days: string[]; today: string; trucks: Truck[]; trips: Trip[]; waiting: StopCard[]; people: Person[] }
export interface Fit { truck_id: number; name: string; stops: number; position: number; warnings: string[] }

export interface Task { kind: string; title: string; text: string; button: string; link: string; order_id: number | null }
export interface Today { today: string; now: Task[]; soon: Task[]; board: Board }

export type Listed = OrderFacts & { customer: string; total: string; balance: string; is_overdue: boolean }
export interface OrderPage { count: number; page: number; pages: number; orders: Listed[] }

export interface CustomerFacts { id: number; name: string; company_name: string; email: string; phone: string; note: string }
/** needs_truck: planned for the next days, and no truck knows about it. */
export type OrderStop = StopCard & { needs_truck: boolean; truck: string; crew: string[]; signed_by: string; signature: [number, number][][]; done_at: string | null }
export interface HistoryLine { id: number; at: string; actor: string; action: string; old: string; new: string }
export interface SentItem { item_id: number; code: string; name: string; count: number }
export interface OfficeOrder extends OrderFacts {
  source: string; customer: CustomerFacts | null; contact: { name: string; phone: string; company_name: string } | null; address: string; place: Place; place_notes: string[]; ground: string; options: Record<string, boolean>
  discount: { percent: string; reason: string }; most_discount: string; plan: PlanFacts; steps: StepFacts[]; money: Money & { can_refund: string; reminded_at: string | null }; documents: DocumentFacts[]
  is_signed: boolean; hold: { until: string; kind: string; reason: string } | null; quote_ends_on: string | null; stops: OrderStop[]
  points: { id: number; kind: string; text: string; at: string; is_solved: boolean }[]; photos: PhotoFacts[]
  returns: { counts: CountFacts[]; all_back: boolean; damages: DamageFacts[]; sent: SentItem[]; crew: Record<string, { back: number; damaged: number }> }
  messages: Message[]; changes: ChangeFacts[]; history: HistoryLine[]; versions: { number: number; total: string; reason: string; at: string; by: string }[]
  cancel: (Refund & { paid: string }) | null; can_change: boolean
}

export type Level = 'free' | 'tight' | 'full' | 'short'
export interface Timeline {
  first: string; days: string[]; today: string; groups: { slug: string; name: string }[]
  items: { id: number; code: string; name: string; group: string; owned: number; cells: { free: number; usable: number; used: number; level: Level }[] }[]
}
export interface UsedBy { id: number; number: number; title: string; event_date: string; state: string; pieces: number }
export interface StockChange { id: number; kind: 'owned' | 'repair' | 'partner'; quantity: number; first: string | null; last: string | null; reason: string; by: string; at: string; is_open: boolean }
export interface StockDay {
  id: number; code: string; name: string; day: string; owned: number; partner: number; repair: number; held: number; booked: number; free: number; missing: number
  cleaning_days: number; orders: UsedBy[]; changes: StockChange[]
}

/** 385 minutes become "6 h 25 min". */
export function hoursText(minutes: number): string {
  const [hours, rest] = [Math.floor(minutes / 60), Math.round(minutes % 60)]
  // The spaces hold together, so "10 h 55 min" never breaks in the middle.
  return [hours && `${hours}\u00a0h`, rest && `${rest}\u00a0min`].filter(Boolean).join('\u00a0') || '0\u00a0min'
}

/** "2027-06-12" and 3 become "2027-06-15". Days have no time, so no clock change can move them. */
export const addDays = (day: string, days: number) => new Date(Date.parse(`${day}T00:00:00Z`) + days * 86_400_000).toISOString().slice(0, 10)
const SHORT = new Intl.DateTimeFormat('en-US', { weekday: 'short', day: 'numeric', timeZone: 'UTC' })
const NUMERIC = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
/** "Sat 12" */
export const shortDay = (day: string) => {
  const parts = SHORT.formatToParts(new Date(`${day}T00:00:00Z`))
  return `${parts.find((part) => part.type === 'weekday')!.value} ${parts.find((part) => part.type === 'day')!.value}`
}
/** "Jun 12, 2027" */
export const plainDay = (day: string) => NUMERIC.format(new Date(`${day}T00:00:00Z`))

// ------------------------------------------------ messages

export interface Segment { text: string; mark: string }
export interface MessageFacts {
  id: number; source: string; name: string; email: string; phone: string; title: string; start: string; language: 'en' | 'es'
  state: 'new' | 'quoted' | 'answered' | 'closed'; state_words: string; draft_state: '' | 'waiting' | 'ready' | 'failed'
  received_at: string; answered_at: string | null; answered_by: string
}
export interface InboxPage { counts: Record<'new' | 'answered' | 'closed', number>; page: number; pages: number; messages: (MessageFacts & { summary: string })[] }
/** One fact of a message: its value, the words that prove it, and what to know about it */
export interface FactField {
  name: string; label: string; value: string | number | null; text: string; words: string; note: string; origin: '' | 'message' | 'planner' | 'person'; read: string
}
export interface MessageDetail extends MessageFacts {
  subject: Segment[]; body: Segment[]; notices: string[]; answer: string; order: { id: number; number: string; title: string } | null; fields: FactField[]
  draft: {
    provider: string; label: string; wishes: { words: string; code: string; name: string; quantity: number; wanted: boolean }[]; unknown: string[]; questions: string[]
    thrown: { name: string; label: string; value: string | number; words: string; reason: string }[]; reply: string; quote_words: string
  } | null
  event: { look: PlanView; usual: string[]; left_out: string[]; budget_words: string } | null
  no_event: string
}
