/** What the server tells about the company itself: items, texts, customers, reports. The same names as in backend/app/services. */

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
