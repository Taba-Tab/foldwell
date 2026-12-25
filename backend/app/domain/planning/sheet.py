"""The plan from above as SVG, for pages without JavaScript, for emails and for printed documents on the screen."""

from collections.abc import Iterable, Mapping
from html import escape
from math import cos, radians, sin
from typing import NamedTuple

from app.domain.planning.layout import Yard
from app.domain.planning.pieces import Piece, body, is_cover, placed
from app.domain.planning.shapes import bounds
from app.domain.planning.symbols import Shape2D, symbol


class Measure(NamedTuple):
    """A measuring line with its number."""

    x1: float
    y1: float
    x2: float
    y2: float
    text: str
    # Middle of the number. It moves along the line, or to the other side of the piece, until nothing is in its way.
    x: float
    y: float


def extent(pieces: Iterable[Piece], yard: Yard | None = None) -> tuple[float, float, float, float]:
    """Left, top, right and bottom of everything on the sheet."""
    boxes = [bounds(body(piece)) for piece in pieces]
    if yard:
        boxes.append((yard.x - yard.width / 2, yard.y - yard.depth / 2, yard.x + yard.width / 2, yard.y + yard.depth / 2))
    if not boxes:
        return -20, -15, 20, 15
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


# Height of a number and half of its width per letter, in feet
HIGH, WIDE = 3.6, 0.62
STEPS = (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8)


def measures(pieces: Iterable[Piece]) -> list[Measure]:
    """Length and width of tents, and the length of dance floors. The same calculation as in frontend/src/plan/measures.ts."""
    pieces = list(pieces)
    things = [bounds(body(piece)) for piece in pieces if not is_cover(piece)]

    def is_free(left: float, top: float, right: float, bottom: float) -> bool:
        return not any(thing[0] < right and thing[2] > left and thing[1] < bottom and thing[3] > top for thing in things)

    def measure(start: float, end: float, sides: list[tuple[float, int]], along: bool, needed: bool = True) -> list[Measure]:
        text = f"{end - start:.0f} ft"
        half = len(text) * WIDE
        options = []
        for near, out in sides:
            low, high = sorted((near, near + out * HIGH))
            for step in STEPS:
                middle = start + (end - start) * step
                room = (middle - half, low, middle + half, high) if along else (low, middle - half, high, middle + half)
                options.append((near, middle, near + out * 1.7, is_free(*room)))
        found = next((option for option in options if option[3]), options[0] if needed else None)
        if not found:
            return []
        near, middle, beside, _ = found
        return [Measure(start, near, end, near, text, middle, beside) if along else Measure(near, start, near, end, text, beside, middle)]

    lines: list[Measure] = []
    known: set[tuple[float, float, str]] = set()
    for piece in pieces:
        if piece.kind not in ("tent", "dance-floor"):
            continue
        left, top, right, bottom = bounds(body(piece))
        # The posts of the light frame stand 2 ft beside the dance floor.
        gap = 2.6 if piece.kind == "tent" else 3.6
        # Two tents in one line need one number, as on every architect's plan. A dance floor between stage and bar gets none:
        # a number that nobody can read is worse than no number, and the list says the size as well.
        if (left, right, "along") not in known:
            lines += measure(left, right, [(bottom + gap, 1), (top - gap, -1)], along=True, needed=piece.kind == "tent")
        if piece.kind == "tent" and (top, bottom, "across") not in known:
            lines += measure(top, bottom, [(left - gap, -1), (right + gap, 1)], along=False)
        known |= {(left, right, "along"), (top, bottom, "across")}
    return lines


# Inches that are free for the drawing on a sheet of US Letter paper, above the title block
PAPER = (10.0, 5.5)
SCALES = (4, 5, 6, 8, 10, 12, 16, 20, 24, 30, 40, 50, 60, 80, 100, 200, 400)


def print_scale(pieces: Iterable[Piece], yard: Yard | None = None) -> int:
    """How many feet one inch of the printed plan shows. Always a number that is on an architect's ruler."""
    left, top, right, bottom = extent(pieces, yard)
    needed = max((right - left + 12) / PAPER[0], (bottom - top + 12) / PAPER[1])
    return next((scale for scale in SCALES if scale >= needed), SCALES[-1])


def points(shape: Shape2D, x: float, y: float, turn: float, stretch: float = 1) -> list[tuple[float, float]]:
    """The corners of a shape on the sheet. A circle gives its middle."""
    name, _, *n = shape
    if name == "rect":
        px, py, w, d, _ = n
        local = [(px - w / 2, py - d / 2), (px + w / 2, py - d / 2), (px + w / 2, py + d / 2), (px - w / 2, py + d / 2)]
    elif name == "circle":
        local = [(n[0], n[1])]
    else:
        local = list(zip(n[::2], n[1::2], strict=True))
    c, s = cos(radians(turn)), sin(radians(turn))
    return [(x + px * stretch * c - py * s, y + px * stretch * s + py * c) for px, py in local]


def _svg_shape(shape: Shape2D, x: float, y: float, turn: float, stretch: float) -> str:
    look = shape[1]
    if shape[0] == "circle":
        [(cx, cy)] = points(shape, x, y, turn)
        return f'<circle class="{look}" cx="{cx:.2f}" cy="{cy:.2f}" r="{shape[4]}"/>'
    corners = " ".join(f"{px:.2f},{py:.2f}" for px, py in points(shape, x, y, turn, stretch))
    return f'<{"polygon" if shape[0] == "rect" else "polyline"} class="{look}" points="{corners}"/>'


def symbol_svg(model: str, size: tuple[float, float], unit: str = "") -> str:
    """One single part from above, for lists and for the page of an item. With a unit, in or ft, its length and width stand beside it."""
    shapes = symbol(model, size)
    corners = [point for shape in shapes for point in _reach(shape)] or [(-1.0, -1.0), (1.0, 1.0)]
    left, right = min(x for x, _ in corners), max(x for x, _ in corners)
    top, bottom = min(y for _, y in corners), max(y for _, y in corners)
    # Letters have the same height on the screen for a chair and for a tent.
    whole = max(right - left, (bottom - top) * 1.4)
    edge, letter = whole * (0.17 if unit else 0.06), whole * 0.055
    out = [
        f'<svg class="plan-sheet symbol" xmlns="http://www.w3.org/2000/svg" viewBox="{left - edge:.2f} {top - edge:.2f} '
        f'{right - left + 2 * edge:.2f} {bottom - top + 2 * edge:.2f}" aria-hidden="true" focusable="false">'
    ]
    out += [_svg_shape(shape, 0, 0, 0, 1) for shape in shapes]
    if unit:
        (width, depth), gap = size, edge * 0.42
        x, y = left - gap - letter * 0.95, bottom + gap + letter * 0.95
        out.append(f'<g class="measure"><line x1="{-width / 2:.2f}" y1="{bottom + gap:.2f}" x2="{width / 2:.2f}" y2="{bottom + gap:.2f}"/>')
        out.append(f'<text x="0" y="{y:.2f}" font-size="{letter:.3f}">{length_text(width, unit)}</text>')
        out.append(f'<line x1="{left - gap:.2f}" y1="{-depth / 2:.2f}" x2="{left - gap:.2f}" y2="{depth / 2:.2f}"/>')
        out.append(f'<text x="{x:.2f}" y="0" font-size="{letter:.3f}" transform="rotate(-90 {x:.2f} 0)">{length_text(depth, unit)}</text></g>')
    out.append("</svg>")
    return "".join(out)


def length_text(length: float, unit: str) -> str:
    return f"{length * 12:.0f} in" if unit == "in" else f"{length:g} ft"


def _reach(shape: Shape2D) -> list[tuple[float, float]]:
    if shape[0] == "circle":
        _, _, x, y, r = shape
        return [(x - r, y - r), (x + r, y + r)]
    return points(shape, 0, 0, 0)


def svg(pieces: list[Piece], yard: Yard | None = None, title: str = "", models: Mapping[str, str] | None = None, edge: float = 6) -> str:
    """The whole plan. Colors come from the style sheet of the page, so the same drawing works on blue and on white paper."""
    left, top, right, bottom = extent(pieces, yard)
    out = [
        f'<svg class="plan-sheet" xmlns="http://www.w3.org/2000/svg" viewBox="{left - edge:.1f} {top - edge:.1f} '
        f'{right - left + 2 * edge:.1f} {bottom - top + 2 * edge:.1f}" role="img" aria-label="{escape(title)}">'
    ]
    if yard:
        out.append(f'<rect class="yard" x="{yard.x - yard.width / 2}" y="{yard.y - yard.depth / 2}" width="{yard.width}" height="{yard.depth}"/>')
    for piece in sorted(pieces, key=is_cover):
        out.append(f'<g class="piece {piece.kind}">')
        for part in placed(piece):
            for shape in symbol((models or {}).get(part.code, part.code)):
                out.append(_svg_shape(shape, part.x, part.y, part.turn, part.length or 1))
        out.append("</g>")
    for line in measures(pieces):
        turned = f' transform="rotate(-90 {line.x} {line.y})"' if line.x1 == line.x2 else ""
        out.append(f'<g class="measure"><line x1="{line.x1}" y1="{line.y1}" x2="{line.x2}" y2="{line.y2}"/>')
        out.append(f'<text x="{line.x}" y="{line.y}"{turned}>{line.text}</text></g>')
    out.append("</svg>")
    return "".join(out)
