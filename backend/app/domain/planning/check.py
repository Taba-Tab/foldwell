"""Looks for mistakes in a drawing and says what is wrong in plain words.

A plan drawn by layout.py has no problems. They appear when somebody moves, adds or removes pieces by hand.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from math import ceil

from app.domain.planning.layout import Yard, wheelchair_places
from app.domain.planning.pieces import SEATED, Piece, body, is_cover, parts, places
from app.domain.planning.rules import DEFAULT_RULES, Rules
from app.domain.planning.shapes import Box, Shape, bounds, gap, reach, sticks_out, turned

ERROR, WARNING = "error", "warning"
TOUCH = 0.05  # rounding, not a real overlap


@dataclass(frozen=True, slots=True)
class Problem:
    code: str
    level: str
    message: str
    pieces: list[str] = field(default_factory=list)
    # A better place for the first piece, when there is one nearby
    fix: tuple[float, float] | None = None


NAMES = {
    "round-table": "table", "long-table": "table", "cocktail-table": "high table", "chair-block": "chairs", "dance-floor": "dance floor", "stage": "stage",
    "bar": "bar", "buffet": "buffet", "dj": "DJ table", "lounge": "sofa corner", "light-frame": "light frame", "chair-stack": "spare chairs", "tent": "tent",
}  # fmt: skip


def short_name(piece: Piece, names: Mapping[str, str] | None = None) -> str:
    if piece.kind == "single":
        return (names or {}).get(piece.size, piece.size.replace("-", " ")).lower()
    return NAMES[piece.kind]


def the(piece: Piece, names: Mapping[str, str] | None = None) -> str:
    return f"the {short_name(piece, names)}"


def feet(value: float) -> str:
    rounded = max(0, round(value * 2) / 2)
    return f"{rounded:g} ft"


def needed_way(a: Piece, b: Piece, rules: Rules) -> float:
    """How much free ground has to stay between two pieces."""
    kinds = {a.kind, b.kind}
    if kinds <= SEATED or "single" in kinds or "chair-stack" in kinds:
        return 0
    if kinds & {"dj", "stage"} and kinds & {"dance-floor", "light-frame", "dj", "stage"}:
        return 0
    if kinds & {"bar", "buffet"} and (kinds & (SEATED | {"dance-floor", "stage", "lounge"}) or kinds <= {"bar", "buffet"}):
        return 2 if kinds == {"bar"} else rules.way if kinds & SEATED else 3
    if "dance-floor" in kinds and kinds & SEATED:
        return rules.way
    return 0


def tables_too_close(a: Piece, b: Piece, rules: Rules) -> float | None:
    """The distance between the middles, when chairs of two tables stand in each other's way."""
    if a.kind == b.kind == "round-table":
        distance = gap(Box(a.x, a.y, 0, 0), Box(b.x, b.y, 0, 0))
        return distance if distance < rules.round_spacing_min - TOUCH else None
    return None


def pair_problem(a: Piece, b: Piece, shape_a: Shape, shape_b: Shape, rules: Rules, names: Mapping[str, str] | None) -> Problem | None:
    """The most important problem between two pieces on the ground."""
    ids = [a.id, b.id]
    free = gap(shape_a, shape_b)
    if free < -TOUCH:
        both = "Two tables stand" if a.kind in SEATED and b.kind in SEATED else f"{the(a, names).capitalize()} and {the(b, names)} stand"
        return Problem("overlap", ERROR, f"{both} in the same place.", ids)
    middle = tables_too_close(a, b, rules)
    if middle is not None:
        return Problem("tables_close", WARNING, f"Two round tables are only {feet(middle)} apart. With chairs they need {rules.round_spacing_min:g} ft.", ids)
    way = needed_way(a, b, rules)
    if free < way - TOUCH:
        goal = b if b.kind in ("bar", "buffet", "dance-floor") else a
        return Problem("narrow_way", WARNING, f"The way to {the(goal, names)} is only {feet(free)} wide. {way:g} ft are comfortable.", ids)
    singles = {p.size: p for p in (a, b) if p.kind == "single"}
    if "heater" in singles and free < rules.heater_gap and "umbrella" in (a.size, b.size):
        return Problem("heater", ERROR, f"A heater stands only {feet(free)} from an umbrella. Keep {rules.heater_gap:g} ft to anything made of fabric.", ids)
    return None


def tent_problem(piece: Piece, shape: Shape, tent: Piece, area: Box, rules: Rules, names: Mapping[str, str] | None) -> Problem | None:
    """Ground pieces stand completely inside a tent or leave its edge free."""
    ids = [piece.id, tent.id]
    free = gap(shape, area)
    if free >= max(rules.tent_ring, rules.heater_gap, rules.generator_gap):
        return None
    outside = sticks_out(shape, area)
    name = the(piece, names).capitalize()
    if piece.kind == "single" and piece.size in ("heater", "generator"):
        wanted = rules.heater_gap if piece.size == "heater" else rules.generator_gap
        if free < wanted - TOUCH:
            where = "inside a tent" if free < 0 else f"only {feet(free)} from a tent"
            return Problem(piece.size, ERROR, f"{name} stands {where}. It needs {wanted:g} ft.", ids)
        return None
    if free < -TOUCH and outside > 0.6 + TOUCH:
        return Problem("tent_edge", WARNING, f"{name} stands half outside the tent.", ids)
    if -TOUCH <= free < rules.tent_ring - TOUCH:
        message = f"{name} is only {feet(free)} from the tent. Keep {rules.tent_ring:g} ft free for ropes and stakes."
        return Problem("tent_ring", WARNING, message, ids)
    return None


def wheelchair_problem(piece: Piece, others: Iterable[tuple[Piece, Shape]]) -> Problem | None:
    """Behind a wheelchair place 3 ft stay free, so that a person can roll in and out."""
    if not piece.open or piece.kind not in SEATED:
        return None
    for part in parts(piece):
        if part.code != "wheelchair-place":
            continue
        back = 3.4 if piece.kind != "chair-block" else 0
        side = -2.0 if piece.kind == "chair-block" else 0
        x, y = turned(0, back, part.turn)
        x, y = turned(part.x + x + side, part.y + y, piece.turn)
        way = Box(piece.x + x, piece.y + y, 2.5, 2.8, piece.turn + part.turn)
        for other, shape in others:
            if other.id != piece.id and gap(way, shape) < -TOUCH:
                return Problem("wheelchair_way", WARNING, "A wheelchair place is blocked. Keep 3 ft free behind it.", [piece.id, other.id])
    return None


def count_problems(pieces: list[Piece], guests: int, rules: Rules) -> list[Problem]:
    problems = []
    missing = guests - places(pieces)
    if missing > 0:
        verb = "guest has" if missing == 1 else "guests have"
        problems.append(Problem("seats", ERROR, f"{missing} {verb} no place yet."))
    has_seats = any(piece.kind in SEATED for piece in pieces)
    wanted, found = wheelchair_places(guests, rules), sum(piece.open for piece in pieces if piece.kind in SEATED)
    if has_seats and found < wanted:
        problems.append(Problem("wheelchair_places", WARNING, f"The plan has {found} of {wanted} wheelchair places. One in twenty places should be one."))
    return problems


def yard_problem(piece: Piece, shape: Shape, yard: Yard, names: Mapping[str, str] | None, rules: Rules = DEFAULT_RULES) -> Problem | None:
    over = sticks_out(shape, Box(yard.x, yard.y, yard.width, yard.depth))
    if over > TOUCH:
        return Problem("yard", ERROR, f"{the(piece, names).capitalize()} stands {feet(ceil(over * 2) / 2)} outside your yard.", [piece.id])
    if piece.kind == "tent" and -over < rules.tent_ring - TOUCH:
        message = f"The tent is only {feet(-over)} from the edge of your yard. Keep {rules.tent_ring:g} ft free for ropes and stakes."
        return Problem("yard_ring", WARNING, message, [piece.id])
    return None


Sizes = Mapping[str, tuple[float, float]]


def check(
    pieces: list[Piece], guests: int, yard: Yard | None = None, rules: Rules = DEFAULT_RULES, sizes: Sizes | None = None, names: Mapping[str, str] | None = None
) -> list[Problem]:
    """All problems of a drawing. The serious ones come first."""
    shapes = {piece.id: body(piece, sizes) for piece in pieces}
    ground = [(piece, shapes[piece.id]) for piece in pieces if not is_cover(piece)]
    tents = [(piece, shapes[piece.id]) for piece in pieces if piece.kind == "tent"]
    problems = count_problems(pieces, guests, rules)
    for i, (piece, shape) in enumerate(ground):
        problems += piece_problems(piece, shape, ground[i + 1 :], tents, rules, names)
        blocked = wheelchair_problem(piece, ground)
        problems += [blocked] if blocked else []
    for i, (tent, area) in enumerate(tents):
        for other, second in tents[i + 1 :]:
            free = gap(area, second)
            if free < rules.tent_gap - TOUCH:
                problems.append(tents_close(tent, other, free, rules))
    if yard:
        problems += [found for piece in pieces if (found := yard_problem(piece, shapes[piece.id], yard, names))]
    return sorted(problems, key=lambda problem: problem.level != ERROR)


def tents_close(tent: Piece, other: Piece, free: float, rules: Rules) -> Problem:
    if free < -TOUCH:
        return Problem("overlap", ERROR, "Two tents stand in the same place.", [tent.id, other.id])
    return Problem("tent_gap", WARNING, f"Two tents are only {feet(free)} apart. Fire departments ask for {rules.tent_gap:g} ft.", [tent.id, other.id])


Ground = list[tuple[Piece, Shape]]


def piece_problems(piece: Piece, shape: Shape, others: Ground, tents: Ground, rules: Rules, names: Mapping[str, str] | None = None) -> Iterator[Problem]:
    """One after the other, so that the search for a free place can stop at the first one."""
    near = reach(shape) + rules.heater_gap
    for other, second in others:
        if abs(piece.x - other.x) + abs(piece.y - other.y) > 1.5 * (near + reach(second)):
            continue
        problem = pair_problem(piece, other, shape, second, rules, names)
        if problem:
            yield problem
    for tent, area in tents:
        problem = tent_problem(piece, shape, tent, area, rules, names)  # type: ignore[arg-type]
        if problem:
            yield problem


def find_place(
    piece: Piece, pieces: list[Piece], yard: Yard | None, rules: Rules, sizes: Sizes | None = None, inside: Piece | None = None, far: int = 60
) -> Piece | None:
    """The nearest place without a problem around the present one, in steps of 1 ft and further away in steps of 2 ft. `inside` keeps it in one tent."""
    others = [(other, body(other, sizes)) for other in pieces if other.id != piece.id and not is_cover(other)]
    tents = [(other, body(other, sizes)) for other in pieces if other.id != piece.id and other.kind == "tent"]
    fits = place_test(piece, others, tents, yard, rules, sizes, inside)
    for distance in [*range(min(far, 20) + 1), *range(22, far + 1, 2)]:
        along = range(-distance, distance + 1, 1 if distance <= 20 else 2)
        ring = [(dx, dy) for dx in along for dy in ((-distance, distance) if abs(dx) != distance else along)] if distance else [(0, 0)]
        for dx, dy in sorted(ring, key=lambda step: step[0] ** 2 + step[1] ** 2):
            moved = piece.at(piece.x + dx, piece.y + dy)
            if fits(moved):
                return moved
    return None


def place_test(
    piece: Piece, others: Ground, tents: Ground, yard: Yard | None, rules: Rules, sizes: Sizes | None, inside: Piece | None
) -> Callable[[Piece], bool]:
    room = body(inside, sizes) if inside else None

    def fits(moved: Piece) -> bool:
        shape = body(moved, sizes)
        if isinstance(room, Box) and sticks_out(shape, room) > 0:
            return False
        if yard and yard_problem(moved, shape, yard, None):
            return False
        if moved.kind == "tent":
            return all(gap(shape, area) >= rules.tent_gap - TOUCH for _, area in tents) and not any(
                tent_problem(other, second, moved, shape, rules, None)  # type: ignore[arg-type]
                for other, second in others
            )
        return next(piece_problems(moved, shape, others, tents, rules), None) is None

    return fits


def with_fixes(problems: list[Problem], pieces: list[Piece], yard: Yard | None, rules: Rules = DEFAULT_RULES, sizes: Sizes | None = None) -> list[Problem]:
    """Adds a better place to every problem that moving one piece can solve. At most six, because each one takes a moment."""
    by_id = {piece.id: piece for piece in pieces}
    solved = []
    for number, problem in enumerate(problems):
        fix = None
        if problem.pieces and number < 6:
            better = find_place(by_id[problem.pieces[0]], pieces, yard, rules, sizes, far=25)
            fix = (better.x, better.y) if better else None
        solved.append(Problem(problem.code, problem.level, problem.message, problem.pieces, fix))
    return solved


def outline(pieces: Iterable[Piece]) -> tuple[float, float]:
    boxes = [bounds(body(piece)) for piece in pieces]
    return max(b[2] for b in boxes) - min(b[0] for b in boxes), max(b[3] for b in boxes) - min(b[1] for b in boxes)
