"""The pieces of a drawing and what each of them consists of.

A piece is what a person moves: a table together with its chairs, a bar, a tent. `parts` breaks it down into rental items
with their exact places. Everything else reads these parts: the plan from above, the paper model, the price, the stock,
the load list and the setup plan. That is why they can never disagree.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import lru_cache
from math import atan2, cos, degrees, hypot, pi, sin
from typing import NamedTuple

from app.domain.planning.rules import TENTS
from app.domain.planning.shapes import Box, Circle, Shape, turned


@dataclass(frozen=True, slots=True)
class Piece:
    """One movable thing on the sheet. x and y are its center in feet, x to the right and y to the front."""

    id: str
    kind: str
    x: float = 0
    y: float = 0
    turn: int = 0
    size: str = ""  # a tent size like "40x60", "umbrella" on a high table, or the item code of a single piece
    seats: int = 0
    open: int = 0  # wheelchair places among the seats. They stay without a chair.
    chair: str = ""
    cloth: str = ""  # an item code: a cloth, or a runner on a long table
    cols: int = 0  # panels, decks, counters, chairs in a row, or the width of a light frame in feet
    rows: int = 0
    walls: int = 0  # side walls of a tent or backdrop panels of a stage
    lanterns: int = 0
    uplights: int = 0

    def at(self, x: float, y: float, turn: int | None = None) -> Piece:
        return replace(self, x=x, y=y, turn=self.turn if turn is None else turn % 360)


class Part(NamedTuple):
    """One rental item, or a mark for the drawing, with its place inside the piece."""

    code: str
    x: float = 0
    y: float = 0
    turn: float = 0
    lift: float = 0  # height above the ground
    length: float = 0  # only for things that are cut to length, like light strings


# Drawn, but not rented
MARKS = {"wheelchair-place", "dj-gear", "string"}
SEATED = {"round-table", "long-table", "chair-block"}
COVERS = {"tent", "light-frame", "shade-sail"}

TABLE_HEIGHT = 2.5
STAGE_HEIGHT = 1.0
CHAIRS_PER_STACK = 10
STRING_LENGTH = 50
# How items that the owner has added are drawn, by their code: like one of our own, or as a box, for example "box:8x4x3"
Models = Mapping[str, str]
# A wheelchair rolls 19 inches under the table, as the ADA standards allow.
WHEELCHAIR_ROUND, WHEELCHAIR_LONG = 3.0, 1.9

# Ground that a single item covers: a radius, or width and depth
SINGLES: dict[str, float | tuple[float, float]] = {
    "table-round-60": 2.5, "table-round-48": 2.0, "table-long-8": (8, 2.5), "table-long-6": (6, 2.5), "table-cocktail": 1.25,
    "chair-resin": (1.5, 1.6), "chair-chiavari": (1.4, 1.5), "chair-folding": (1.5, 1.6), "stool-bar": (1.3, 1.3),
    "sofa": (6, 3), "armchair": (3, 3), "table-coffee": (3.5, 2),
    "stage-deck": (8, 4), "stage-steps": (3, 2), "stage-backdrop": (8, 0.6), "access-ramp": (3, 12), "dance-panel": (4, 4),
    "light-post": 1.0, "uplight": 0.4, "power-box": (1.5, 1), "generator": (5, 3),
    "bar-counter": (6, 2.5), "buffet-counter": (8, 2.5), "drink-tub": 1.1,
    "heater": 1.0, "umbrella": 1.25, "fan": 1.2, "shade-sail": (12, 12), "side-wall": (20, 0.5),
}  # fmt: skip
# What a new item can be drawn like. A chair or a cloth can then be chosen at every table.
PATTERNS = frozenset(SINGLES) - {"side-wall"} | {"cloth-round-120", "cloth-long-8", "cloth-cocktail", "runner"}
# The automatic drawing never needs these. All others have to stay in the catalog.
NEVER_DRAWN = frozenset({"fan", "generator", "runner", "shade-sail", "table-round-48"})


def box_model(width: float, depth: float, height: float) -> str:
    return f"box:{width:g}x{depth:g}x{height:g}"


def dress(piece: Piece, models: Models) -> Piece:
    """The same piece for drawing and measuring. Prices and stock count the pieces as they are, with the codes of the items."""
    if not models:
        return piece
    size = models.get(piece.size, piece.size) if piece.kind == "single" else piece.size
    return replace(piece, size=size, chair=models.get(piece.chair, piece.chair), cloth=models.get(piece.cloth, piece.cloth))


def ground_of(model: str) -> float | tuple[float, float]:
    """The ground that a single item covers: a radius, or width and depth."""
    if model.startswith("box:"):
        width, depth, _ = map(float, model.removeprefix("box:").split("x"))
        return width, depth
    return SINGLES.get(model, 1.0)


def evenly(count: int, length: float) -> list[float]:
    """Places for `count` things along a line, counted from its middle."""
    return [length * ((i + 0.5) / count - 0.5) for i in range(count)]


def round_seats(count: int, wheel: int) -> list[Part]:
    """Chairs evenly around a round table. Wheelchair places come first and face the front of the piece."""
    seats = []
    for i in range(count):
        # Seat 0 looks to the front. The next ones alternate left and right, so open places stay together.
        a = pi / 2 + (i + 1) // 2 * (1 if i % 2 else -1) * 2 * pi / count
        r = WHEELCHAIR_ROUND if i < wheel else 3.45
        seats.append(Part("wheelchair-place" if i < wheel else "chair", round(cos(a) * r, 2), round(sin(a) * r, 2), round(degrees(a) - 90, 1)))
    return seats


def long_seats(count: int, wheel: int) -> list[Part]:
    """Four places on each long side. Wheelchair places are at the ends of the front side."""
    order = [(-3, 1), (3, 1), (-3, -1), (3, -1), (-1, 1), (1, 1), (-1, -1), (1, -1)]
    return [
        Part("wheelchair-place" if i < wheel else "chair", x, side * (WHEELCHAIR_LONG if i < wheel else 2.15), 0 if side > 0 else 180)
        for i, (x, side) in enumerate(order[:count])
    ]


def block_seats(piece: Piece) -> list[Part]:
    """Rows of chairs that look to the back of the piece. Wheelchair places are at the end of every second row."""
    seats = []
    for i in range(piece.seats):
        row, col = divmod(i, piece.cols)
        wheel = col == 0 and row % 2 == 0 and row // 2 < piece.open
        seats.append(Part("wheelchair-place" if wheel else "chair", 1 + col * 2 - piece.cols, 1.5 + row * 3 - piece.rows * 1.5))
    return seats


def strands(width: float, depth: float) -> list[Part]:
    """Light strings around a frame and across it, hung from post to post."""
    w, d = width / 2, depth / 2
    lines = [(-w, -d, w, -d), (w, -d, w, d), (w, d, -w, d), (-w, d, -w, -d), (-w, -d, w, d), (w, -d, -w, d)]
    return [
        Part("string", (x1 + x2) / 2, (y1 + y2) / 2, round(degrees(atan2(y2 - y1, x2 - x1)), 2), 11, round(hypot(x2 - x1, y2 - y1), 2))
        for x1, y1, x2, y2 in lines
    ]


def tent_sides(size: str) -> list[tuple[float, float, float, int]]:
    """Length, middle and direction of the sides: back, left, right, front. The ridge runs along x."""
    width, length = TENTS[size]
    return [(length, 0, -width / 2, 0), (width, -length / 2, 0, 90), (width, length / 2, 0, 90), (length, 0, width / 2, 0)]


def wall_places(size: str, sections: int) -> list[Part]:
    """Side walls of at most 20 ft: first along the back, then left, right and front."""
    places = []
    for length, x, y, turn in tent_sides(size):
        count = -(-int(length) // 20)
        for along in evenly(count, length):
            places.append(Part("side-wall", x + (0 if turn else along), y + (along if turn else 0), turn, 0, length / count))
    return places[:sections]


def walls_for(size: str, sides: int) -> int:
    """How many side walls close the back, then also the left, right and front side."""
    return sum(-(-int(length) // 20) for length, *_ in tent_sides(size)[:sides])


def _tent(p: Piece) -> list[Part]:
    width, length = TENTS[p.size]
    lanterns = [Part("lantern-set", x, 0, 0, 9) for x in evenly(p.lanterns, length)]
    edge = [(x, side * (width / 2 - 0.8)) for side in (-1, 1) for x in evenly(-(-p.uplights // 2), length)]
    uplights = [Part("uplight", x, y) for x, y in edge[: p.uplights]]
    return [Part(f"tent-{p.size}"), *wall_places(p.size, p.walls), *lanterns, *uplights]


def _stage(p: Piece) -> list[Part]:
    decks = [Part("stage-deck", 8 * i + 4 - 4 * p.cols, 4 * j + 2 - 2 * p.rows) for j in range(p.rows) for i in range(p.cols)]
    backdrop = [Part("stage-backdrop", 8 * i + 4 - 4 * p.walls, 0.3 - 2 * p.rows, 0, STAGE_HEIGHT) for i in range(p.walls)]
    steps = Part("stage-steps", -4 * p.cols - 1, 2 * p.rows - 1.5, 90)
    ramp = [Part("access-ramp", 4 * p.cols + 1.5, 6 - 2 * p.rows, 0)] if p.open else []
    return [*decks, steps, *ramp, *backdrop, Part("power-box", 4 * p.cols - 1.5, -2 * p.rows - 0.6)]


def _bar(p: Piece) -> list[Part]:
    counters = [Part("bar-counter", 6 * i + 3 - 3 * p.cols, 0.5) for i in range(p.cols)]
    tubs = [Part("drink-tub", 6 * i + 3 - 3 * p.cols, -2.6) for i in range(p.cols)]
    stools = [Part("stool-bar", x, 2.6, 0) for x in evenly(p.cols * 3, p.cols * 6)] if p.chair else []
    return counters + tubs + stools


def parts(piece: Piece) -> tuple[Part, ...]:
    """All rental items and marks of a piece, placed around its center and not turned yet."""
    return _parts(replace(piece, id="", x=0, y=0, turn=0))


@lru_cache(maxsize=4096)
def _parts(p: Piece) -> tuple[Part, ...]:
    """Fifteen equal tables are taken apart once, whatever their place is."""
    return tuple(_take_apart(p))


def _take_apart(p: Piece) -> list[Part]:
    cloth = [Part(p.cloth)] if p.cloth else []
    seats: list[Part] = []
    match p.kind:
        case "tent":
            return _tent(p)
        case "round-table":
            seats = round_seats(p.seats, p.open)
            things = [Part("table-round-60"), *cloth] + ([Part("napkin-set", lift=TABLE_HEIGHT)] if p.cloth else [])
        case "long-table":
            seats = long_seats(p.seats, p.open)
            things = [Part("table-long-8"), *cloth]
        case "cocktail-table":
            things = [Part("table-cocktail"), *cloth] + ([Part("umbrella")] if p.size == "umbrella" else [])
        case "chair-block":
            seats, things = block_seats(p), []
        case "dance-floor":
            # Every second panel is turned, which makes the pattern of the floor.
            grid = [(i, j) for j in range(p.rows) for i in range(p.cols)]
            things = [Part("dance-panel", 4 * i + 2 - 2 * p.cols, 4 * j + 2 - 2 * p.rows, 90 * ((i + j) % 2)) for i, j in grid]
        case "stage":
            return _stage(p)
        case "bar":
            return _bar(p)
        case "buffet":
            middles = [8 * i + 4 - 4 * p.cols for i in range(p.cols)]
            things = [Part("buffet-counter", x) for x in middles]
            things += [Part("chafing-dish", x + dx, 0, 0, TABLE_HEIGHT + 0.5) for x in middles for dx in (-2.5, 0, 2.5)]
        case "dj":
            things = [Part("table-long-6", 0, 1), Part("cloth-long-8", 0, 1), Part("dj-gear", 0, 1, 0, TABLE_HEIGHT), Part("power-box", 2.6, -2)]
        case "lounge":
            things = [Part("sofa", 0, -3, 180), Part("armchair", -4.6, 1.2, 90), Part("armchair", 4.6, 1.2, 270), Part("table-coffee", 0, 1)]
        case "light-frame":
            w, d = p.cols / 2, p.rows / 2
            return [Part("light-post", x, y) for x, y in ((-w, -d), (w, -d), (w, d), (-w, d))] + strands(p.cols, p.rows)
        case "chair-stack":
            stacks = -(-p.seats // CHAIRS_PER_STACK)
            seats = [Part("chair", 2 * (i // CHAIRS_PER_STACK) + 1 - stacks, 0, 0, round(0.32 * (i % CHAIRS_PER_STACK), 2)) for i in range(p.seats)]
            things = []
        case "single":
            return [Part(p.size)]
        case _:
            raise ValueError(f"Unknown kind of piece: {p.kind}")
    return things + [seat._replace(code=p.chair) if seat.code == "chair" else seat for seat in seats]


def placed(piece: Piece) -> list[Part]:
    """All parts with their places on the sheet."""
    result = []
    for part in parts(piece):
        x, y = turned(part.x, part.y, piece.turn)
        result.append(part._replace(x=round(piece.x + x, 2), y=round(piece.y + y, 2), turn=round((part.turn + piece.turn) % 360, 1)))
    return result


def strings_for(length: float) -> int:
    """Strings hang through a little, and they are rented in strands of 50 ft."""
    return -int(-length * 1.06 // STRING_LENGTH)


def bill(pieces: Iterable[Piece]) -> dict[str, int]:
    """How many of each rental item the drawing needs. This list is the only source for price, stock and trucks."""
    count: Counter[str] = Counter()
    for piece in pieces:
        found = parts(piece)
        count.update(part.code for part in found if part.code not in MARKS)
        length = sum(part.length for part in found if part.code == "string")
        if length:
            count["string-50"] += strings_for(length)
    return dict(sorted(count.items()))


def body(p: Piece) -> Shape:
    """The ground a piece covers, together with the people on its chairs."""
    match p.kind:
        case "tent":
            return Box(p.x, p.y, TENTS[p.size][1], TENTS[p.size][0], p.turn)
        case "round-table":
            return Circle(p.x, p.y, 4.4)
        case "cocktail-table":
            return Circle(p.x, p.y, 2.6 if p.seats else 1.25)
        case "single":
            size = ground_of(p.size)
            return Circle(p.x, p.y, size) if isinstance(size, int | float) else Box(p.x, p.y, size[0], size[1], p.turn)
    width, depth = {
        "long-table": (8.0, 6.0),
        "chair-block": (p.cols * 2.0, p.rows * 3.0),
        "dance-floor": (p.cols * 4.0, p.rows * 4.0),
        "stage": (p.cols * 8 + (6.4 if p.open else 4.2), max(p.rows * 4 + 2.2, (24 - 4 * p.rows) if p.open else 0)),
        "bar": (p.cols * 6.0, 7.0),
        "buffet": (p.cols * 8.0, 3.0),
        "dj": (8.0, 6.0),
        "lounge": (12.4, 9.0),
        "light-frame": (float(p.cols), float(p.rows)),
        "chair-stack": (2.0 * max(1, -(-p.seats // CHAIRS_PER_STACK)), 2.0),
    }[p.kind]
    return Box(p.x, p.y, width, depth, p.turn)


def wheelchair_ways(piece: Piece) -> list[Box]:
    """The 3 ft behind every wheelchair place that stay free, so that a person can roll in and out."""
    ways = []
    for part in parts(piece):
        if part.code == "wheelchair-place":
            x, y = turned(-2.0, 0, part.turn) if piece.kind == "chair-block" else turned(0, 3.4, part.turn)
            x, y = turned(part.x + x, part.y + y, piece.turn)
            ways.append(Box(piece.x + x, piece.y + y, 2.5, 2.8, piece.turn + part.turn))
    return ways


def places(pieces: Iterable[Piece]) -> int:
    """How many people have a place: on a chair, in a wheelchair or at a high table."""
    return sum(piece.seats for piece in pieces if piece.kind != "chair-stack")


def is_cover(piece: Piece) -> bool:
    """Tents, light frames and shade sails stand above other pieces."""
    return piece.kind in COVERS or (piece.kind == "single" and piece.size in COVERS)
