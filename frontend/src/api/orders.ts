/** Orders as the server tells them to customer, office and crew. The same words as in backend/app/services/order_view.py. */

import type { PlanDocument } from '@/plan/types'

import type { PlanView, Price } from './plans'

export interface OrderFacts {
  id: number; number: number; code: string; state: string; state_words: string; title: string; kind: string; guests: number
  event_date: string; delivery_day: string; pickup_day: string; version: number; revision: number; needs_person: string
}
export interface PlanFacts { title: string; words: string; tent: string; size: string; scale: string; document: PlanDocument; price: Price; total: string }
export interface Entry { id: number; kind: string; label: string; amount: string; at: string; has_receipt: boolean; corrects: number | null; reference: string }
export interface Money { charged: string; paid: string; refunded: string; balance: string; due_on: string; is_overdue: boolean; words: string; entries: Entry[] }
export interface StopFacts { id: number; kind: 'delivery' | 'pickup'; day: string; window: [number, number]; state: string; words: string; signed_by: string; done_at: string | null }
export interface CountFacts { item_id: number; name: string; sent: number; back: number; damaged: number; missing: number; note: string }
export interface DamageFacts {
  id: number; item_id: number; name: string; kind: string; quantity: number; text: string; amount: string; state: string; repair_days: number
  photo: number | null; note: string; agrees: boolean | null; until: string | null
}
export interface Returns { counts: CountFacts[]; all_back: boolean; damages: DamageFacts[] }
export interface Message { id: number; author: 'customer' | 'office'; text: string; at: string; seen: boolean }
export interface PhotoFacts { id: number; purpose: string; caption: string; at: string }
export interface ChangeFacts { id: number; state: string; note: string; answer: string; document: PlanDocument; old_total: string; new_total: string; at: string; answered_at: string | null }
export interface NextStep { text: string; button: string; action: string; is_urgent: boolean }
export interface StepFacts { name: string; done: boolean; day: string | null; note: string }
export interface DocumentFacts { name: string; file: string; note: string }
export interface Refund { refund: string; kept: string; reason: string }

export interface PortalEvent extends OrderFacts {
  plan: PlanFacts; address: string; next: NextStep; steps: StepFacts[]; money: Money; documents: DocumentFacts[]; delivery: StopFacts | null; pickup: StopFacts | null
  photos: PhotoFacts[]; returns: Returns; messages: Message[]; changes: ChangeFacts[]; can_change: boolean; cancel: Refund | null
}
export type PortalListed = OrderFacts & { next: NextStep; plan: PlanFacts }

/** What another drawing would change for an order that exists already */
export interface ChangeView extends PlanView { items: { code: string; name: string; old: number; new: number }[]; old_total: string; new_total: string; more: string }

export interface Place {
  gate?: string; steps?: string; slope?: string; power?: string; parking?: string; note?: string
  delivery_part?: 'morning' | 'afternoon'; pickup_part?: 'morning' | 'afternoon'; exact_hour?: number
}
export interface ContractFacts { version: number; file_id: number; signer: string; signed_at: string; fingerprint: string }
export type BookingStep = 'details' | 'contract' | 'pay' | 'booked' | 'quote' | 'expired' | 'cancelled' | 'paid_too_late'
export interface BookingDetails { name: string; email: string; phone: string; company_name: string; address: string; ground: string; title: string; place: Place }
export interface Booking extends OrderFacts {
  step: BookingStep; is_mine: boolean; plan: PlanFacts; plan_code: string; held_until: string | null; quote_ends_on: string | null; quote_over: boolean
  due: { amount: string; purpose: string; rest: string; words: string } | null; due_on: string; business: { name: string; phone: string; email: string }
  details?: BookingDetails | null
  /** Only in the demo: an invented customer with a signature, for people who do not want to type */
  example?: { details: BookingDetails; signature: [number, number][][] } | null
  contract?: ContractFacts | null; terms?: { title: string; text: string }[]; permit?: { text: string; link: string } | null
  money?: Money; options?: Record<string, boolean>; free_until?: string; cancel?: Refund | null
}
export interface PaymentState { state: 'open' | 'paid' | 'declined' | 'expired'; amount: string; is_rest: boolean; order_state: string; needs_person: string; is_final: boolean }

export interface Session { role: 'visitor' | 'customer' | 'crew' | 'office' | 'owner'; name: string; customer_id: number | null; csrf: string; is_copy: boolean; copy_ends_at: string | null; demo: boolean; bookings: string[] }
export interface Letter {
  id: number; kind: string; to_name: string; to_address: string; subject: string; text: string; state: string; at: string; sent_at: string | null; order_id: number | null
  /** Its link opens an account, so the office cannot read it. */
  is_private: boolean
}

// -------------------------------------------------------------- moments, always in the time of San Diego

const ZONE = 'America/Los_Angeles'
const MOMENT = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: ZONE })
const CLOCK = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit', timeZone: ZONE })
const DAY = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: ZONE })
const small = (text: string) => text.replace(' AM', ' am').replace(' PM', ' pm').replace(' AM', ' am').replace(' PM', ' pm')
/** "Dec 24, 6:35 pm" */
export const momentText = (at: string) => small(MOMENT.format(new Date(at)))
/** "6:35 pm" */
export const clockOf = (at: string) => small(CLOCK.format(new Date(at)))
/** "Dec 24, 2026" */
export const dayOf = (at: string) => DAY.format(new Date(at))

/** Minutes after midnight as people write them: 495 becomes "8:15 am". */
export function minuteText(minute: number): string {
  const hour = Math.floor(minute / 60) % 24
  const rest = minute % 60
  return `${hour % 12 || 12}${rest ? `:${String(rest).padStart(2, '0')}` : ''} ${hour < 12 ? 'am' : 'pm'}`
}
export const windowText = ([start, end]: [number, number]) => `${minuteText(start)} to ${minuteText(end)}`
