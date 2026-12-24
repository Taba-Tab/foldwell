/** Prices, availability and plans, as the server sends them. Amounts are texts like "6482.10", so nothing is rounded on the way. */

import type { Answers, PlanDocument, SentPiece, Style } from '@/plan/types'

export interface PriceLine { kind: string; code: string; name: string; quantity: number; unit_price: string; amount: string; rule: string }
export interface Price { lines: PriceLine[]; before_tax: string; tax: string; total: string; deposit: string; pay_all_now: boolean; delivery_known: boolean; zone: string }
export interface Shortage { code: string; name: string; wanted: number; free: number; day: string }
export interface WayOut { kind: string; text: string; button: string; total: string; document: PlanDocument }
export interface Availability { free: boolean; message: string; shortages: Shortage[]; ways: WayOut[] }
export interface PlanProblem { code: string; level: string; message: string; pieces: string[]; fix: [number, number] | null }
export interface Version { style: Style; words: string; tent: string; total: string; pieces: SentPiece[] }

export interface PlanView {
  document: PlanDocument
  title: string
  words: string
  tent: string
  size: string
  scale: string
  price: Price
  availability: Availability
  delivery_day: string
  pickup_day: string
  day_problem: string
  problems: PlanProblem[]
  versions: Version[]
  counts: Record<string, number>
  code: string
  name: string
  version: number
  is_own: boolean
}

export type { Answers }

/** "6482.10" becomes "$6,482.10", whole dollars stay short. */
export function dollars(amount: string | number, short = false): string {
  const value = Number(amount)
  const cents = !short && Math.abs(value % 1) > 0.001
  return value.toLocaleString('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 })
}

/** The large price of the title block: the cents are smaller, like on a price tag. */
export function bigPrice(amount: string): string {
  const [whole, cents] = dollars(Number(amount)).split('.')
  return cents ? `${whole}<small>.${cents}</small>` : whole!
}

const DAY = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'long', day: 'numeric', timeZone: 'UTC' })
const MONTH_DAY = new Intl.DateTimeFormat('en-US', { month: 'long', day: 'numeric', timeZone: 'UTC' })
const LONG_DAY = new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
/** "2027-06-12" becomes "Sat, June 12". Event days have no time and no time zone. */
export const dayText = (day: string) => DAY.format(new Date(`${day}T00:00:00Z`))
export const monthDay = (day: string) => MONTH_DAY.format(new Date(`${day}T00:00:00Z`))
export const longDay = (day: string) => LONG_DAY.format(new Date(`${day}T00:00:00Z`))
