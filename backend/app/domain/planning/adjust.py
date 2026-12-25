"""Changes the number of guests of a drawing that somebody arranged by hand, without touching what they placed."""

from dataclasses import replace

from app.domain.planning.check import find_place
from app.domain.planning.layout import Wishes, Yard, draw, wheelchair_places
from app.domain.planning.pieces import SEATED, Models, Piece, body, dress, is_cover, places, wheelchair_ways
from app.domain.planning.programs import program_for
from app.domain.planning.rules import DEFAULT_RULES, Rules, Seating
from app.domain.planning.shapes import bounds, gap

SEATS = {"round-table": 8, "long-table": 8, "cocktail-table": 6}


def free_id(name: str, pieces: list[Piece]) -> str:
    """The next free number for a new piece: table-12 when table-11 exists."""
    used = {piece.id for piece in pieces}
    number = 1
    while f"{name}-{number}" in used:
        number += 1
    return f"{name}-{number}"


def keep_and_fit(pieces: list[Piece], wishes: Wishes, yard: Yard | None, rules: Rules = DEFAULT_RULES, models: Models | None = None) -> list[Piece]:
    """Everybody gets a place, and every piece that is not needed for that stays exactly where it is."""
    # Items of the owner need the ground of what they are drawn like. At the end they get their own codes back.
    codes = {piece.id: piece.size for piece in pieces if piece.kind == "single"}
    kept = [dress(piece, models or {}) if piece.kind == "single" else piece for piece in pieces]
    missing = wishes.guests - places(kept)
    if missing < 0:
        kept = _fewer_places(kept, -missing)
    elif missing > 0:
        kept = _fill_tables(kept, missing)
        missing = wishes.guests - places(kept)
        kept = _more_tables(kept, missing, wishes, yard, rules) if missing else kept
    return [replace(piece, size=codes[piece.id]) if piece.id in codes else piece for piece in _wheelchairs(kept, wishes.guests, rules)]


def _fewer_places(pieces: list[Piece], surplus: int) -> list[Piece]:
    """Takes away the newest tables first, and single chairs at the end."""
    result = []
    for piece in reversed(pieces):
        if surplus and piece.kind in SEATS and 0 < piece.seats <= surplus:
            surplus -= piece.seats
            continue
        if surplus and piece.seats and piece.kind != "chair-stack":
            taken = min(surplus, piece.seats - 1)
            surplus -= taken
            piece = replace(piece, seats=piece.seats - taken, open=min(piece.open, piece.seats - taken))
        result.append(piece)
    return result[::-1]


def _fill_tables(pieces: list[Piece], missing: int) -> list[Piece]:
    """Empty places at the tables that are already there come first."""
    result = []
    for piece in pieces:
        room = SEATS.get(piece.kind, 0) - piece.seats if piece.seats else 0
        added = min(missing, max(0, room))
        missing -= added
        result.append(replace(piece, seats=piece.seats + added) if added else piece)
    return result


def _more_tables(pieces: list[Piece], missing: int, wishes: Wishes, yard: Yard | None, rules: Rules) -> list[Piece]:
    """New tables stand in the tents if there is room. Otherwise they come with their own tent beside everything else."""
    seating = program_for(wishes.kind, wishes.style, wishes.cover, wishes.seating).seating
    kind = {Seating.ROUND: "round-table", Seating.LONG: "long-table", Seating.STANDING: "cocktail-table"}.get(seating)
    pattern = next((piece for piece in pieces if piece.kind == kind and piece.seats), None)
    tents = [piece for piece in pieces if piece.kind == "tent"]
    while pattern and missing > 0:
        seats = min(missing, SEATS[pattern.kind])
        table = replace(pattern, id=free_id("table", pieces), seats=seats, open=0, turn=pattern.turn if pattern.kind == "long-table" else 0)
        found = next((place for tent in tents if (place := find_place(table.at(tent.x, tent.y), pieces, yard, rules, inside=tent, far=40))), None)
        if not found and not tents:
            found = find_place(table, pieces, yard, rules)
        if not found:
            break
        pieces = [*pieces, found]
        missing -= seats
    return pieces if missing <= 0 else [*pieces, *_beside(pieces, missing, wishes, rules)]


def _beside(pieces: list[Piece], missing: int, wishes: Wishes, rules: Rules) -> list[Piece]:
    """A second dining area for the missing guests, to the left of everything."""
    extra = [piece for piece in draw(replace(wishes, guests=max(missing, 1), yard=None), rules).pieces if piece.kind in {"tent", "cocktail-table", *SEATED}]
    extra = [piece for piece in extra if piece.kind != "cocktail-table" or piece.seats]
    left = min(bounds(body(piece))[0] for piece in pieces) if pieces else 0
    right = max(bounds(body(piece))[2] for piece in extra)
    known, result = list(pieces), []
    for piece in extra:
        name = free_id("tent" if piece.kind == "tent" else "chairs" if piece.kind == "chair-block" else "table", known)
        moved = replace(piece.at(piece.x + left - right - rules.tent_gap, piece.y), id=name)
        known.append(moved)
        result.append(moved)
    return result


def _wheelchairs(pieces: list[Piece], guests: int, rules: Rules) -> list[Piece]:
    """Missing wheelchair places go to tables that have none yet: first to those with a free way, the front ones before the others."""
    wanted = wheelchair_places(guests, rules) - sum(piece.open for piece in pieces if piece.kind in SEATED)
    if wanted <= 0:
        return pieces
    ground = [(piece.id, body(piece)) for piece in pieces if not is_cover(piece)]

    def is_blocked(table: Piece) -> bool:
        ways = wheelchair_ways(replace(table, open=1))
        return any(gap(way, shape) < 0 for way in ways for name, shape in ground if name != table.id)

    tables = [piece for piece in pieces if piece.kind in SEATS and piece.seats > 1 and not piece.open]
    tables.sort(key=lambda piece: (is_blocked(piece), -piece.y, piece.x))
    chosen = {piece.id for piece in tables[: max(0, wanted)] if piece.kind != "cocktail-table"}
    return [replace(piece, open=1) if piece.id in chosen else piece for piece in pieces]
