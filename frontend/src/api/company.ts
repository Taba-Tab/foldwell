/** What the server tells about the company itself: items, texts, customers, reports. The same names as in backend/app/services. */

import type { Listed, MessageFacts } from './office'
import type { Letter } from './orders'
import type { PlanDocument } from '@/plan/types'

/** One line of a history, for example a price before and after */
export interface Change { at: string; actor: string; action: string; old: string; new: string }
/** A value and its name, for lists to choose from */
export type Choice = [value: string, name: string]

// ------------------------------------------------ catalog

export interface ItemRow {
  id: number; code: string; name: string; size_text: string; price: string; setup_included: boolean; setup_price: string; owned: number; cleaning_days: number
  is_active: boolean; is_own: boolean
  /** An address, or nothing. Then the drawing from above takes its place. */
  picture: string
  model: string
}
export interface GroupRow { code: string; name: string; summary: string; address: string; path: string; items: ItemRow[] }
export interface CatalogPage { groups: GroupRow[]; names: Choice[]; count: number; old: number }
export interface ItemFields {
  name: string; group: string; summary: string; included: string; size_text: string; need_text: string; price: string; setup_included: boolean; setup_price: string
  replace_price: string; width: string; depth: string; height: string; weight: string; volume: string; setup_minutes: string; cleaning_days: number
  guests_per_piece: string | null; substitutes: string[]; drawn_like: string; address: string
}
export interface ItemDetail extends ItemRow {
  fields: ItemFields; path: string; picture_id: number | null; why_it_stays: string; is_used: boolean; history: Change[]
}
export interface ItemChoices { groups: Choice[]; patterns: Choice[]; items: Choice[] }

// ---------------------------------------------------------------- website texts

export interface PageRow {
  key: string; name: string; path: string; kind: 'page' | 'idea' | 'area'
  /** All fields of the page, those with own words, and those with a draft */
  texts: number; changed: number; drafts: number
}

export interface TextFact {
  name: string; label: string; kind: 'line' | 'text' | 'list' | 'picture'; most: number
  published: string; draft: string | null; original: string; is_original: boolean
}

export interface PageTexts {
  key: string; name: string; path: string
  /** Only pages of ideas and towns can be renamed. For all others this is empty. */
  address: string
  fields: TextFact[]
  /** What the words in braces stand for */
  facts: Record<string, string>
}

export interface TextVersion { value: string; at: string | null; by: string }

// ---------------------------------------------------------------- guide and assistant

export interface ArticleRow { id: number; title: string; path: string; start: string; /** Questions in the last 90 days */ asked: number }
export interface GuidePage { topics: { name: string; articles: ArticleRow[] }[] }
export interface ArticleFields { title: string; topic: string; body: string; other_words: string; address: string }
export interface ArticleChoices { topics: string[]; facts: Record<string, string> }
export interface ArticleDetail extends ArticleChoices { id: number; path: string; fields: ArticleFields; versions: TextVersion[]; history: Change[] }

export interface OpenQuestion {
  id: number; text: string; at: string
  /** The words of the question that say something about its subject */
  words: string
  /** The message in the inbox, when the visitor has passed the question on */
  inquiry: number | null
  shown: string[]
}
export interface OpenQuestions { count: number; page: number; pages: number; questions: OpenQuestion[] }
export interface Taught { text: string; is_settled: boolean; finds: string[] }

export interface AssistantPage {
  state: { provider: string; model: string; spent: string; limit: string; percent: number; state: 'ok' | 'warning' | 'stopped' | 'off'; is_demo: boolean }
  calls: { name: string; count: number; failed: number; cost: string; seconds: number }[]
  readers: { label: string; messages: number; values: number; wrong: number; missed: number }[]
  corrections: { inquiry: number; title: string; at: string; field: string; read: string; right: string }[]
}

// ---------------------------------------------------------------- lists from a spreadsheet

export type RowAction = 'new' | 'change' | 'same' | 'wrong' | 'open'

export interface ListFacts {
  id: number; file_name: string; state: 'open' | 'done' | 'undone'; at: string; done_at: string | null; by: string
  counts: Partial<Record<RowAction, number>>
}

export interface ListRow {
  line: number; code: string; name: string; action: RowAction
  problems: { column: string; text: string }[]
  /** What, before and after */
  changes: [string, string, string][]
}

export interface ListDetail extends ListFacts {
  columns: { title: string; sample: string }[]
  /** Our fields, each with the column of the file that belongs to it */
  fields: { key: string; label: string; is_needed: boolean; column: number | null }[]
  rows: ListRow[]; page: number; pages: number
}

// ---------------------------------------------------------------- customers

export interface CustomerFields { name: string; company_name: string; email: string; phone: string; kind: string; language: string; note: string }

export interface CustomerPage {
  count: number; page: number; pages: number
  customers: (CustomerFields & { id: number; events: number; last: string | null; total: string; open: string })[]
}

export interface CustomerDetail extends CustomerFields {
  id: number; since: string; orders: Listed[]; messages: MessageFacts[]; history: Change[]; choices: { kinds: Choice[]; languages: Choice[] }
}

// ---------------------------------------------------------------- emails

export interface OutboxPage { count: number; page: number; pages: number; letters: Letter[]; kinds: Choice[]; failed: number; really_sends: boolean }

// ---------------------------------------------------------------- everything that was changed

export interface ActivityPage {
  count: number; page: number; pages: number; areas: Choice[]; actors: string[]
  /** `name` and `link` lead to the thing that was changed */
  lines: (Change & { id: number; name: string; link: string })[]
}

// ---------------------------------------------------------------- reports

export interface MonthOfMoney { month: string; name: string; booked: string; paid: string; orders: number }

export interface ReportFacts {
  months: number
  money: MonthOfMoney[]
  open: { total: string; orders: number; too_much: string; too_much_orders: number; parts: { key: string; name: string; amount: string; orders: number }[] }
  busy: { from: string; saturdays: number; items: { code: string; name: string; owned: number; percent: number; full_days: number }[] }
  refused: { code: string; name: string; tries: number; days: number; short: number; lost: string; cost: string }[]
}

// ---------------------------------------------------------------- settings

export interface SettingField {
  /** With its section, for example "booking.deposit_percent". `name` is the part behind the point. */
  key: string; name: string; section: string; label: string; unit: string; help: string; kind: 'number' | 'time' | 'text' | 'email' | 'tel'
  is_whole: boolean; low: number; high: number; value: string; normal: string
}
export interface TownRow { id: number; code: string; name: string; zips: string[]; price: string; minutes: number; path: string }
export interface TruckRow { id: number; name: string; volume: number; weight: number; is_active: boolean }

export interface SettingsPage {
  parts: { key: string; name: string; fields: SettingField[] }[]
  open_orders: number; examples: Choice[]; towns: TownRow[]; trucks: TruckRow[]; history: Change[]
}

export interface ExampleFacts { total: string; deposit: string; tent: string; size: string; words: string; document: PlanDocument; problems: string[] }
export interface SettingsExample { now: ExampleFacts; then: ExampleFacts }

// ---------------------------------------------------------------- the team

export interface TeamMember {
  id: number; name: string; email: string; phone: string; role: 'owner' | 'office' | 'crew'; role_name: string
  state: 'active' | 'waiting' | 'left'; days: number; is_me: boolean
}
export interface TeamPage { people: TeamMember[]; history: Change[]; has_mailbox: boolean }

// ---------------------------------------------------------------- the system

export interface SystemPage {
  parts: { name: string; tone: 'ok' | 'wait' | 'act' | 'off'; words: string; text: string }[]
  backup_at: string | null
  failed: { id: number; name: string; at: string | null; tries: number; reason: string }[]
  errors: { number: string; at: string; method: string; route: string; kind: string }[]
}
