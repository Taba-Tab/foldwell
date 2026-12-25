/** The drawing as the server sends it. The same shape is defined in backend/app/schemas/plans.py. */

export type PieceKind =
  | 'tent' | 'round-table' | 'long-table' | 'cocktail-table' | 'chair-block' | 'dance-floor' | 'stage' | 'bar' | 'buffet' | 'dj' | 'lounge'
  | 'light-frame' | 'chair-stack' | 'single'

/** What a person moves: a table with its chairs, a bar, a tent. Everything in feet, y points to the front. */
export interface Piece {
  id: string
  kind: PieceKind
  x: number
  y: number
  turn: number
  size: string
  seats: number
  open: number
  chair: string
  cloth: string
  cols: number
  rows: number
  walls: number
  lanterns: number
  uplights: number
}

/** The server leaves out every value that is normal, so a plan stays small. */
export type SentPiece = Partial<Piece> & Pick<Piece, 'id' | 'kind' | 'x' | 'y'>

const NORMAL = { turn: 0, size: '', seats: 0, open: 0, chair: '', cloth: '', cols: 0, rows: 0, walls: 0, lanterns: 0, uplights: 0 }

export const complete = (piece: SentPiece): Piece => ({ ...NORMAL, ...piece })

export function slim(piece: Piece): SentPiece {
  const { id, kind, x, y, ...rest } = piece
  const changed = Object.entries(rest).filter(([name, value]) => value !== NORMAL[name as keyof typeof NORMAL])
  return { id, kind, x, y, ...Object.fromEntries(changed) }
}

/** How items that the owner has added are drawn, by their code: like one of our own, or as a box such as "box:8x4x3". */
export type Models = Readonly<Record<string, string>>

/** The same pieces for drawing and measuring. Names and lists need the codes of the items, so they use the pieces as they are. */
export function dressed(pieces: Piece[], models: Models = {}): Piece[] {
  if (!Object.keys(models).length) return pieces
  const look = (code: string) => (Object.hasOwn(models, code) ? models[code]! : code)
  return pieces.map((piece) => ({ ...piece, size: piece.kind === 'single' ? look(piece.size) : piece.size, chair: look(piece.chair), cloth: look(piece.cloth) }))
}

export type Style = 'simple' | 'classic' | 'full'
export type Cover = 'tent' | 'sky' | 'hall'
export type Seating = 'round' | 'long' | 'rows' | 'standing'
export type Ground = 'grass' | 'gravel' | 'asphalt' | 'concrete'

export interface Options {
  set_up_furniture: boolean
  exact_window: boolean
  late_pickup: boolean
  waiver: boolean
}

export interface Answers {
  kind: string
  guests: number
  event_date: string
  zip: string
  style: Style
  cover: Cover
  seating: Seating | null
  yard: { width: number; depth: number } | null
  ground: Ground
  delivery_day: string | null
  pickup_day: string | null
  options: Options
}

export interface PlanDocument {
  answers: Answers
  pieces: SentPiece[]
  yard_x?: number
  yard_y?: number
  touched?: boolean
  /** The server writes this into every drawing, so nobody needs the catalog to draw it. */
  models?: Models
}
