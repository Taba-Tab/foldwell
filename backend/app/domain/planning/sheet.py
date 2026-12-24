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
    """A measuring line with its text."""

    x1: float
    y1: float
    x2: float
    y2: float
    text: str


def extent(pieces: Iterable[Piece], yard: Yard | None = None) -> tuple[float, float, float, float]:
    """Left, top, right and bottom of everything on the sheet."""
    boxes = [bounds(body(piece)) for piece in pieces]
    if yard:
        boxes.append((yard.x - yard.width / 2, yard.y - yard.depth / 2, yard.x + yard.width / 2, yard.y + yard.depth / 2))
    if not boxes:
        return -20, -15, 20, 15
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def measures(pieces: Iterable[Piece]) -> list[Measure]:
    """Length and width of tents, the length of dance floors and stages."""
    lines = []
    for piece in pieces:
        if piece.kind not in ("tent", "dance-floor"):
            continue
        left, top, right, bottom = bounds(body(piece))
        # The posts of the light frame stand 2 ft beside the dance floor.
        below = bottom + (2.6 if piece.kind == "tent" else 3.6)
        lines.append(Measure(left, below, right, below, f"{right - left:.0f} ft"))
        if piece.kind == "tent":
            lines.append(Measure(left - 2.6, top, left - 2.6, bottom, f"{bottom - top:.0f} ft"))
    return lines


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
        middle_x, middle_y = (line.x1 + line.x2) / 2, (line.y1 + line.y2) / 2
        turned = f' transform="rotate(-90 {middle_x} {middle_y})"' if line.x1 == line.x2 else ""
        out.append(f'<g class="measure"><line x1="{line.x1}" y1="{line.y1}" x2="{line.x2}" y2="{line.y2}"/>')
        out.append(f'<text x="{middle_x}" y="{middle_y - 0.5}"{turned}>{line.text}</text></g>')
    out.append("</svg>")
    return "".join(out)
