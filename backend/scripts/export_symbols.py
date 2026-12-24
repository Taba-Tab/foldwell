"""Writes the shared drawing data for the browser, so that both sides use the same symbols, sizes and names.

python -m scripts.export_symbols

symbols.json holds the lines of every item. parts-cases.json holds examples of pieces with their exact parts. A test of the
browser code compares its own result with them, and a test of the server checks that both files are up to date.
"""

import json
from pathlib import Path
from typing import Any

from app.domain.planning.layout import Wishes, draw
from app.domain.planning.pieces import Piece, bill, parts
from app.domain.planning.rules import KIND_NAMES, TENTS, EventKind, Seating, Style
from app.domain.planning.sheet import measures
from app.domain.planning.symbols import SYMBOLS, poles

GOAL = Path(__file__).resolve().parents[2] / "frontend" / "src" / "plan"


def rounded(value: Any) -> Any:
    if isinstance(value, float):
        return int(value) if value == int(value) else round(value, 3)
    return [rounded(entry) for entry in value] if isinstance(value, list | tuple) else value


def symbols() -> dict[str, Any]:
    return {
        "symbols": {code: rounded(shapes) for code, shapes in SYMBOLS.items()},
        "tents": {size: list(sides) for size, sides in TENTS.items()},
        "poles": {size: rounded(poles(*sides)) for size, sides in TENTS.items()},
        "kinds": {kind.value: name for kind, name in KIND_NAMES.items()},
    }


def cases() -> list[dict[str, Any]]:
    """Every different kind of piece that the planner draws, and a few that people add by hand."""
    found: dict[str, Piece] = {}
    for kind in EventKind:
        for style in Style:
            for seating in (None, *Seating):
                for guests in (24, 120, 290):
                    for piece in draw(Wishes(kind, guests, style, seating=seating)).pieces:
                        found.setdefault(repr(piece.at(0, 0, 0)), piece.at(0, 0, 0))
    by_hand = [Piece(f"single-{code}", "single", size=code) for code in ("heater", "umbrella", "generator", "sofa")]
    by_hand += [Piece("t", "round-table", seats=seats, open=2, chair="chair-resin") for seats in (1, 5, 10)]
    chosen = [*list(found.values())[:: max(1, len(found) // 70)], *by_hand]
    return [
        {"piece": {name: getattr(piece, name) for name in Piece.__slots__}, "parts": [rounded(tuple(part)) for part in parts(piece)], "bill": bill([piece])}
        for piece in chosen
    ]


def measure_cases() -> list[dict[str, Any]]:
    """Whole plans with their measuring lines."""
    plans = [draw(Wishes(kind, guests)).pieces for kind in EventKind for guests in (40, 120, 260)]
    return [
        {
            "pieces": [{name: getattr(piece, name) for name in Piece.__slots__} for piece in pieces],
            "measures": [rounded(tuple(line)) for line in measures(pieces)],
        }
        for pieces in plans
    ]


def files() -> dict[Path, str]:
    return {
        GOAL / "symbols.json": json.dumps(symbols(), separators=(",", ":")) + "\n",
        GOAL / "parts-cases.json": json.dumps(cases(), separators=(",", ":")) + "\n",
        GOAL / "measure-cases.json": json.dumps(measure_cases(), separators=(",", ":")) + "\n",
    }


def main() -> None:
    for path, content in files().items():
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"{path.name}: {len(content) // 1024} KB")


if __name__ == "__main__":
    main()
