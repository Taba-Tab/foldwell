"""A drawing in words: for the text version, for alternative texts, for emails and for the list beside the plan."""

from collections import Counter
from collections.abc import Iterable, Mapping

from app.domain.planning.pieces import SEATED, Piece, bill
from app.domain.planning.rules import TENTS

# A space where no line may break
NBSP = "\u00a0"
CHAIRS = {"chair-resin", "chair-chiavari", "chair-folding"}


def tent_words(size: str) -> str:
    width, length = TENTS[size]
    return f"{width} by {length} ft"


def tents_line(pieces: Iterable[Piece]) -> str:
    """The tents for the title block, for example "40 × 60 ft", "two 30 × 60 ft" or "40 × 40 + 40 × 60 ft"."""
    sizes = Counter(piece.size for piece in pieces if piece.kind == "tent")
    words = [("", "", "two ", "three ")[count] + size.replace("x", NBSP + "×" + NBSP) for size, count in sizes.items()]
    return " + ".join(words) + NBSP + "ft" if words else ""


def piece_name(piece: Piece, names: Mapping[str, str] | None = None) -> str:
    """The name of one piece in the list beside the plan."""
    size = f"{piece.cols * 4} by {piece.rows * 4} ft"
    match piece.kind:
        case "tent":
            return f"Tent {tent_words(piece.size)}"
        case "round-table":
            return f"Round table, {piece.seats} places"
        case "long-table":
            return f"Long table, {piece.seats} places"
        case "cocktail-table":
            return "High table with umbrella" if piece.size == "umbrella" else "High table"
        case "chair-block":
            return f"Rows of chairs, {piece.seats} places"
        case "dance-floor":
            return f"Dance floor {size}"
        case "stage":
            return f"Stage {piece.cols * 8} by {piece.rows * 4} ft"
        case "bar":
            return f"Bar, {piece.cols * 6} ft"
        case "buffet":
            return f"Buffet, {piece.cols * 8} ft"
        case "light-frame":
            return f"Light strings over {piece.cols} by {piece.rows} ft"
        case "chair-stack":
            return f"Spare chairs, {piece.seats}"
        case "dj":
            return "DJ table"
        case "lounge":
            return "Sofa corner"
    return (names or {}).get(piece.size, piece.size.replace("-", " ").capitalize())


def plural(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


def join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1] if parts else ""


def _seats(kinds: Counter[str], count: Mapping[str, int]) -> str:
    chairs = sum(number for code, number in count.items() if code in CHAIRS)
    tables = [plural(kinds[kind], word) for kind, word in (("round-table", "round table"), ("long-table", "long table")) if kinds[kind]]
    if not chairs:
        return plural(kinds["cocktail-table"], "high table")
    return join([*tables, plural(chairs, "chair")]) + ("" if tables else " in rows")


def many(name: str) -> str:
    """bar of 12 ft: bars of 12 ft"""
    first, of, rest = name.partition(" of ")
    return f"{first}s{of}{rest}"


def _others(pieces: list[Piece], kinds: Counter[str], has_chairs: bool) -> list[str]:
    """Everything that is not a tent or a seat, with an article."""
    found = []
    for piece in pieces:
        if piece.kind in ("stage", "dance-floor", "bar", "buffet", "dj", "lounge"):
            name = piece_name(piece)
            found.append(name if name.startswith("DJ") else name[0].lower() + name[1:].replace(", ", " of "))
    named = [f"a {name}" if number == 1 else f"{number} {many(name)}" for name, number in Counter(found).items()]
    if kinds["light-frame"]:
        named.append("light strings")
    if has_chairs and kinds["cocktail-table"]:
        named.append(plural(kinds["cocktail-table"], "high table"))
    return named


def describe(pieces: list[Piece]) -> str:
    """The whole drawing in two or three sentences."""
    count, kinds = bill(pieces), Counter(piece.kind for piece in pieces)
    has_chairs = any(code in CHAIRS for code in count)
    sizes = Counter(piece.size for piece in pieces if piece.kind == "tent")
    tents = join([f"{'tent' if number == 1 else f'{number} tents of'} {tent_words(size)}" for size, number in sizes.items()])
    seats = _seats(kinds, count) if has_chairs or kinds["cocktail-table"] else ""
    first = " with ".join(words for words in (tents, seats) if words)
    first = f"{first[0].upper()}{first[1:]}." if first else ""
    others = _others(pieces, kinds, has_chairs)
    beside = f"{'Beside it' if first else 'The plan has'} {join(others)}." if others else ""
    wheel = sum(piece.open for piece in pieces if piece.kind in SEATED)
    return " ".join(sentence for sentence in (first, beside, f"{plural(wheel, 'wheelchair place')}." if wheel else "") if sentence)
