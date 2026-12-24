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
  /** The plan from above as SVG, only when a page has asked for it */
  picture: string
}

export type { Answers }

const money = (digits: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: digits, maximumFractionDigits: digits })
const EXACT = money(2)
const ROUND = money(0)
/** "6482.1" becomes "$6,482.10", and less than nothing gets a real minus. */
export const dollars = (amount: string | number) => EXACT.format(Number(amount)).replace('-', '−')
/** "$13" for a price list, but "$8.10" when there are cents. */
export const plainDollars = (amount: string | number) => (Number(amount) % 1 ? dollars(amount) : roundDollars(amount))
/** "$4,475", without cents, for comparing */
export const roundDollars = (amount: string | number) => ROUND.format(Number(amount)).replace('-', '−')

/** The large price of the title block: the cents are smaller, like on a price tag. */
export function bigPrice(amount: string): string {
  const [whole, cents] = dollars(amount).split('.')
  return `${whole}<small>.${cents}</small>`
}

const DAY = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'long', day: 'numeric', timeZone: 'UTC' })
const MONTH_DAY = new Intl.DateTimeFormat('en-US', { month: 'long', day: 'numeric', timeZone: 'UTC' })
const LONG_DAY = new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
/** "2027-06-12" becomes "Sat, June 12". Event days have no time and no time zone. */
export const dayText = (day: string) => DAY.format(new Date(`${day}T00:00:00Z`))
/** "Sat, June 12" and "Sat, Sep 12": long names of months do not fit into the title block. */
export const cellDay = (day: string) => dayText(day).replace(/[A-Z][a-z]{5,}/, (month) => month.slice(0, 3))
export const monthDay = (day: string) => MONTH_DAY.format(new Date(`${day}T00:00:00Z`))
export const longDay = (day: string) => LONG_DAY.format(new Date(`${day}T00:00:00Z`))
