/** What a piece is called, for example in the list of the planner and on the phone of the crew. */

import { TENTS } from './parts'
import type { Piece } from './types'

const size = (piece: Piece) => `${piece.cols * 4} by ${piece.rows * 4} ft`

/** The same names as in backend/app/domain/planning/words.py */
export function pieceName(piece: Piece, items: ReadonlyMap<string, { name: string }>): string {
  switch (piece.kind) {
    case 'tent': return `Tent ${TENTS[piece.size]?.join(' by ')} ft`
    case 'round-table': return `Round table, ${piece.seats} places`
    case 'long-table': return `Long table, ${piece.seats} places`
    case 'cocktail-table': return piece.size === 'umbrella' ? 'High table with umbrella' : 'High table'
    case 'chair-block': return `Rows of chairs, ${piece.seats} places`
    case 'dance-floor': return `Dance floor ${size(piece)}`
    case 'stage': return `Stage ${piece.cols * 8} by ${piece.rows * 4} ft`
    case 'bar': return `Bar, ${piece.cols * 6} ft`
    case 'buffet': return `Buffet, ${piece.cols * 8} ft`
    case 'dj': return 'DJ table'
    case 'lounge': return 'Sofa corner'
    case 'light-frame': return `Light strings over ${piece.cols} by ${piece.rows} ft`
    case 'chair-stack': return `Spare chairs, ${piece.seats}`
    case 'single': return items.get(piece.size)?.name ?? piece.size.replaceAll('-', ' ').replace(/^./, (first) => first.toUpperCase())
  }
}
