"""How every part looks in the plan from above.

The same few shapes are used by the plan on the screen, the lines on the blue sheet under the paper model and the drawing
in the PDF. frontend/src/plan/symbols.json is a copy of this list, written by scripts/export_symbols.py.

One shape is a list: [name, line, numbers...]. Lines are "main", "thin", "dash" or "fill". Everything is in feet around the
middle of the part. Things to sit on look to the back, which is up on the drawing.
"""

from typing import Any

from app.domain.planning.pieces import SINGLES
from app.domain.planning.rules import TENTS

Shape2D = list[Any]


def line(x1: float, y1: float, x2: float, y2: float, look: str = "main") -> Shape2D:
    return ["line", look, x1, y1, x2, y2]


def rect(x: float, y: float, w: float, d: float, look: str = "main", radius: float = 0) -> Shape2D:
    return ["rect", look, x, y, w, d, radius]


def circle(x: float, y: float, r: float, look: str = "main") -> Shape2D:
    return ["circle", look, x, y, r]


def path(points: list[float], look: str = "main") -> Shape2D:
    return ["path", look, *points]


def tent(width: int, length: int) -> list[Shape2D]:
    w, d, ridge = length / 2, width / 2, (length - width) / 2
    hips = [line(sx * ridge, 0, sx * w, sy * d, "thin") for sx in (-1, 1) for sy in (-1, 1)]
    top = [line(-ridge, 0, ridge, 0, "thin")] if ridge else []
    return [rect(0, 0, length, width), *hips, *top, *(rect(x, y, 0.8, 0.8, "fill") for x, y in poles(width, length))]


def poles(width: int, length: int) -> list[tuple[float, float]]:
    """Poles stand along the edge, at most 20 ft apart."""
    across, along = -(-width // 20), -(-length // 20)
    xs = [length * (i / along - 0.5) for i in range(along + 1)]
    ys = [width * (i / across - 0.5) for i in range(1, across)]
    return [(x, y) for y in (-width / 2, width / 2) for x in xs] + [(x, y) for x in (-length / 2, length / 2) for y in ys]


def umbrella() -> list[Shape2D]:
    spokes = [line(0, 0, 0, -4.5, "thin"), line(0, 0, 0, 4.5, "thin"), line(-4.5, 0, 4.5, 0, "thin")]
    s = 3.18
    return [circle(0, 0, 4.5, "dash"), *spokes, line(-s, -s, s, s, "thin"), line(-s, s, s, -s, "thin")]


SYMBOLS: dict[str, list[Shape2D]] = {
    **{f"tent-{size}": tent(*sides) for size, sides in TENTS.items()},
    # One foot long. Things that are cut to length are stretched along x.
    "side-wall": [rect(0, 0, 1, 0.5, "fill")],
    "string": [line(-0.5, 0, 0.5, 0, "dash")],
    "lantern-set": [circle(0, 0, 0.9, "thin"), circle(0, 0, 0.35, "fill")],
    "uplight": [circle(0, 0, 0.4, "fill")],
    "table-round-60": [circle(0, 0, 2.5)],
    "table-round-48": [circle(0, 0, 2)],
    "table-long-8": [rect(0, 0, 8, 2.5)],
    "table-long-6": [rect(0, 0, 6, 2.5)],
    "table-cocktail": [circle(0, 0, 1.25)],
    "cloth-round-120": [circle(0, 0, 2.05, "thin")],
    "cloth-long-8": [rect(0, 0, 7.4, 1.9, "thin")],
    "cloth-cocktail": [circle(0, 0, 0.8, "thin")],
    "runner": [rect(0, 0, 8, 0.9, "thin")],
    "napkin-set": [],
    "chair-resin": [rect(0, 0, 1.4, 1.35, "main", 0.3), line(-0.7, 0.72, 0.7, 0.72)],
    "chair-chiavari": [rect(0, 0, 1.3, 1.25), line(-0.65, 0.72, 0.65, 0.72), line(-0.65, 0.4, 0.65, 0.4, "thin")],
    "chair-folding": [rect(0, 0, 1.4, 1.35), line(-0.7, 0.72, 0.7, 0.72), line(-0.7, 0, 0.7, 0, "thin")],
    # Somebody between two wheels, and the ground that stays free. The part below the table is not drawn.
    "wheelchair-place": [
        path([-1.25, -0.2, -1.25, 2, 1.25, 2, 1.25, -0.2], "dash"),
        line(-0.8, -0.2, -0.8, 1.3),
        line(0.8, -0.2, 0.8, 1.3),
        circle(0, 0.55, 0.5, "fill"),
    ],
    "stool-bar": [circle(0, 0, 0.6)],
    "sofa": [rect(0, 0, 6, 2.9, "main", 0.4), path([-3, -1.45, -2.3, -0.4 + -1.05, -2.3, 0.7, 2.3, 0.7, 2.3, -1.45], "thin")],
    "armchair": [rect(0, 0, 2.9, 2.8, "main", 0.4), path([-0.9, -1.4, -0.9, 0.6, 0.9, 0.6, 0.9, -1.4], "thin")],
    "table-coffee": [rect(0, 0, 3.4, 1.8, "main", 0.3)],
    "dance-panel": [rect(0, 0, 4, 4), *(line(-2, y, 2, y, "thin") for y in (-1, 0, 1))],
    "stage-deck": [rect(0, 0, 8, 4), line(-4, -2, 4, 2, "thin"), line(-4, 2, 4, -2, "thin")],
    "stage-steps": [rect(0, 0, 3, 2), line(-1.5, -0.33, 1.5, -0.33, "thin"), line(-1.5, 0.33, 1.5, 0.33, "thin")],
    "stage-backdrop": [rect(0, 0, 8, 0.6, "fill")],
    "access-ramp": [rect(0, 0, 3, 12), line(0, 4.5, 0, -4.5, "thin"), path([-0.7, -3.4, 0, -4.5, 0.7, -3.4], "thin")],
    "light-post": [circle(0, 0, 1, "thin"), circle(0, 0, 0.35, "fill")],
    "power-box": [rect(0, 0, 1.5, 1), path([0.25, -0.4, -0.25, 0.05, 0.25, 0.05, -0.25, 0.4], "thin")],
    "generator": [rect(0, 0, 5, 3), circle(-1.2, 0, 0.9, "thin"), line(0.6, -0.8, 2, -0.8, "thin"), line(0.6, 0.8, 2, 0.8, "thin")],
    "bar-counter": [rect(0, 0, 6, 2.5), line(-3, 0.5, 3, 0.5, "thin")],
    "buffet-counter": [rect(0, 0, 8, 2.5)],
    "chafing-dish": [rect(0, 0, 2, 1.3, "thin", 0.3)],
    "drink-tub": [circle(0, 0, 1.1), circle(0, 0, 0.75, "thin")],
    "heater": [circle(0, 0, 1), circle(0, 0, 0.4, "thin")],
    "umbrella": umbrella(),
    "fan": [circle(0, 0, 1.2), line(-0.85, -0.85, 0.85, 0.85, "thin"), line(-0.85, 0.85, 0.85, -0.85, "thin")],
    "shade-sail": [path([-6, -6, 0, -4.8, 6, -6, 4.8, 0, 6, 6, 0, 4.8, -6, 6, -4.8, 0, -6, -6], "dash")],
    "dj-gear": [circle(-1.4, 0, 0.7, "thin"), circle(1.4, 0, 0.7, "thin"), rect(0, 0, 0.9, 1.2, "thin")],
}


def symbol(model: str, size: tuple[float, float] | None = None) -> list[Shape2D]:
    """The drawing of a part. Items that the owner added later are drawn as a box with their real size."""
    if model in SYMBOLS:
        return SYMBOLS[model]
    known = SINGLES.get(model)
    w, d = size or (known if isinstance(known, tuple) else (2.0, 2.0))
    return [rect(0, 0, w, d), line(-w / 2, -d / 2, w / 2, d / 2, "thin")]
