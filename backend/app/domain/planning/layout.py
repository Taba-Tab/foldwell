"""Draws a complete event from a few answers.

The drawing is built from groups that are put beside or below each other with a fixed distance. So nothing can overlap,
and the ways between the groups are wide enough by construction. The same answers always give the same drawing.
"""

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations_with_replacement
from math import ceil, sqrt

from app.domain.planning.pieces import CHAIRS_PER_STACK, Piece, body, walls_for, wheelchair_ways
from app.domain.planning.programs import MUSIC_DJ, MUSIC_SPEECH, Program, program_for
from app.domain.planning.rules import DEFAULT_RULES, TENTS, Cover, EventKind, Rules, Seating, Style
from app.domain.planning.shapes import bounds, gap, turned

WHEELCHAIR_WAY = 3.0  # feet that a wheelchair needs between two tables with people


@dataclass(frozen=True, slots=True)
class Yard:
    """The edge of the place. x and y are its middle on the sheet."""

    width: float
    depth: float
    x: float = 0
    y: float = 0


@dataclass(frozen=True, slots=True)
class Wishes:
    kind: EventKind
    guests: int
    style: Style = Style.CLASSIC
    cover: Cover = Cover.TENT
    seating: Seating | None = None
    yard: tuple[float, float] | None = None


@dataclass(frozen=True, slots=True)
class Drawing:
    pieces: list[Piece]
    yard: Yard | None = None


# ---------------------------------------------------------------- groups


@dataclass(frozen=True, slots=True)
class Group:
    """Pieces inside a rectangle that starts at 0, 0. `anchor` is the point that stays in place when the number of guests changes."""

    pieces: tuple[Piece, ...]
    w: float
    d: float
    anchor: tuple[float, float] = (0, 0)

    def moved(self, dx: float, dy: float) -> tuple[Piece, ...]:
        return tuple(piece.at(piece.x + dx, piece.y + dy) for piece in self.pieces)


EMPTY = Group((), 0, 0)


def one(piece: Piece) -> Group:
    """A group with a single piece. Sizes are rounded up to even feet, so that middles stay on the grid."""
    left, top, right, bottom = bounds(body(piece.at(0, 0)))
    w, d = 2 * ceil(max(-left, right) - 0.01), 2 * ceil(max(-top, bottom) - 0.01)
    return Group((piece.at(w / 2, d / 2),), w, d)


def _shift(free: float, align: str) -> float:
    return {"start": 0.0, "middle": round(free / 2), "end": free}[align]


def row(groups: Sequence[Group], gap: float, align: str = "start") -> Group:
    """Side by side, from left to right."""
    groups = [group for group in groups if group.pieces]
    if not groups:
        return EMPTY
    depth, x = max(group.d for group in groups), 0.0
    pieces: list[Piece] = []
    anchor = groups[0].anchor
    for i, group in enumerate(groups):
        y = _shift(depth - group.d, align)
        pieces += group.moved(x, y)
        if i == 0:
            anchor = (anchor[0] + x, anchor[1] + y)
        x += group.w + gap
    return Group(tuple(pieces), x - gap, depth, anchor)


def column(groups: Sequence[Group], gap: float, align: str = "start") -> Group:
    """One below the other, from the back to the front."""
    groups = [group for group in groups if group.pieces]
    if not groups:
        return EMPTY
    width, y = max(group.w for group in groups), 0.0
    pieces: list[Piece] = []
    anchor = groups[0].anchor
    for i, group in enumerate(groups):
        x = _shift(width - group.w, align)
        pieces += group.moved(x, y)
        if i == 0:
            anchor = (anchor[0] + x, anchor[1] + y)
        y += group.d + gap
    return Group(tuple(pieces), width, y - gap, anchor)


def quarter_turn(group: Group) -> Group:
    """Turns everything clockwise by 90 degrees."""
    pieces = [piece.at(group.d - piece.y, piece.x, piece.turn + 90) for piece in group.pieces]
    return Group(tuple(pieces), group.d, group.w, (group.d - group.anchor[1], group.anchor[0]))


def margin(group: Group, back: float = 0, front: float = 0, side: float = 0) -> Group:
    return Group(group.moved(side, back), group.w + 2 * side, group.d + back + front, (group.anchor[0] + side, group.anchor[1] + back))


# ---------------------------------------------------------------- how many


def share(total: int, places: int) -> list[int]:
    """Spreads a number evenly over places, for example 13 over 5: 3, 2, 3, 2, 3."""
    return [(i + 1) * total // places - i * total // places for i in range(places)]


def balanced(total: int, places: int) -> list[int]:
    """Like share, but the same from both ends as far as possible."""
    counts = [total // places] * places
    extra = total % places
    middle = (places - 1) / 2
    # Even numbers of extras start at the ends, odd numbers in the middle.
    for i in sorted(range(places), key=lambda i: (abs(i - middle), i) if extra % 2 else (-abs(i - middle), i))[:extra]:
        counts[i] += 1
    return counts


def wheelchair_places(guests: int, rules: Rules) -> int:
    return max(1, ceil(guests * rules.wheelchair_percent / 100))


def round_grid(size: str, spacing: float, rules: Rules) -> tuple[int, int]:
    """Columns and rows of round tables in a tent."""
    width, length = TENTS[size]
    cols, rows = (int((side - 2 * rules.round_edge) // spacing) + 1 for side in (length, width))
    return cols, rows


def tables_in_line(length: float, rules: Rules) -> int:
    """Long tables end to end, with a way after every few tables."""
    count = 0
    while (count + 1) * 8 + count // rules.tables_in_a_row * rules.way <= length:
        count += 1
    return count


def long_grid(size: str, spacing: float, rules: Rules) -> tuple[int, int]:
    """Tables in a line and number of lines."""
    width, length = TENTS[size]
    return tables_in_line(length - 4, rules), int((width - 2 * rules.long_edge) // spacing) + 1


def chair_grid(size: str, rules: Rules) -> tuple[int, int]:
    """Chairs beside the aisle on one side, and number of rows."""
    width, length = TENTS[size]
    beside = int((width - 2 - rules.aisle) // (2 * rules.seat_pitch))
    return min(beside, rules.seats_beside_aisle), int((length - rules.way - 2) // rules.row_pitch)


def standing_grid(size: str) -> tuple[int, int]:
    width, length = TENTS[size]
    return int((length - 6) // HIGH_TABLE) + 1, int((width - 6) // HIGH_TABLE) + 1


HIGH_TABLE = 7.0  # distance between high tables with six people around each
PEOPLE_AT_HIGH_TABLE = 6


def capacity(size: str, seating: Seating, close: bool, rules: Rules) -> int:
    """How many tables fit into a tent, or how many chairs when they stand in rows."""
    match seating:
        case Seating.ROUND:
            cols, rows = round_grid(size, rules.round_spacing_min if close else rules.round_spacing, rules)
        case Seating.LONG:
            cols, rows = long_grid(size, rules.long_spacing_min if close else rules.long_spacing, rules)
        case Seating.ROWS:
            beside, rows = chair_grid(size, rules)
            cols = beside * 2
        case Seating.STANDING:
            cols, rows = standing_grid(size)
    return cols * rows


def guests_per_tent(size: str, spacing: float, rules: Rules = DEFAULT_RULES) -> int:
    cols, rows = round_grid(size, spacing, rules)
    return cols * rows * rules.seats_per_table


@lru_cache(maxsize=4096)
def tent_choices(needed: int, seating: Seating, close: bool, rules: Rules) -> tuple[tuple[str, ...], ...]:
    """All sets of up to three tents that are large enough. First as few tents as possible, then as little cloth as possible."""
    space = {size: capacity(size, seating, close, rules) for size in TENTS}
    area = {size: width * length for size, (width, length) in TENTS.items()}
    fitting = []
    for count in (1, 2, 3):
        for sizes in combinations_with_replacement(TENTS, count):
            if sum(space[size] for size in sizes) >= needed:
                largest, smallest = max(area[s] for s in sizes), min(area[s] for s in sizes)
                fitting.append((count, sum(area[s] for s in sizes), largest - smallest, tuple(sorted(sizes, key=lambda s: -area[s]))))
    fitting.sort()
    return tuple(sizes for *_, sizes in fitting)


# ---------------------------------------------------------------- places to sit


@dataclass(frozen=True, slots=True)
class Room:
    """What one tent, or one part of the ground, has to seat."""

    size: str  # "" without a tent
    tables: int
    seats: list[int]
    number: int


def numbered(name: str, *numbers: int) -> str:
    return "-".join((name, *(str(number + 1) for number in numbers)))


def with_wheelchairs(tables: list[Piece], wanted: int) -> list[Piece]:
    """Puts wheelchair places where a person can reach them. They face the front of the tent wherever that is possible."""
    if tables[0].kind == "round-table":
        return at_round_tables(tables, wanted)

    def stands(table: Piece, left: float, right: float, front: bool) -> bool:
        """Is there another table in front, or beside this one, between these distances?"""
        for other in tables:
            ahead = other.y > table.y if front else abs(other.y - table.y) < 8
            if other is not table and ahead and left < other.x - table.x < right:
                return True
        return False

    order = sorted(range(len(tables)), key=lambda i: tables[i].x)
    front = [i for i in order if not stands(tables[i], -8, 8, True)]
    second = [i for i in front if not stands(tables[i], -13, 0, True) or not stands(tables[i], 0, 13, True)]
    sides = [i for i in order if i not in front and not (stands(tables[i], -99, 0, False) and stands(tables[i], 0, 99, False))]
    opened = Counter((front + second + sides + order)[:wanted])
    return [replace(table, open=min(opened[i], table.seats)) for i, table in enumerate(tables)]


def at_round_tables(tables: list[Piece], wanted: int) -> list[Piece]:
    """One place at a table, because two wheelchairs do not fit side by side there. A turned table lets them face another way."""
    shapes = [body(table) for table in tables]
    middle = sum(table.x for table in tables) / len(tables)

    def is_edge(i: int, turn: int) -> bool:
        """No other table stands on this side of the table."""
        others = (turned(table.x - tables[i].x, table.y - tables[i].y, -turn) for j, table in enumerate(tables) if j != i)
        return not any(ahead > 0 and abs(beside) < 8 for beside, ahead in others)

    def is_free(i: int, turn: int) -> bool:
        ways = wheelchair_ways(replace(tables[i], open=1, turn=turn))
        return all(gap(way, shape) >= 0 for way in ways for j, shape in enumerate(shapes) if j != i)

    def is_reached(i: int) -> bool:
        return all(gap(shapes[i], shape) >= WHEELCHAIR_WAY for j, shape in enumerate(shapes) if j != i)

    order = sorted(range(len(tables)), key=lambda i: tables[i].x)
    front = [(i, 0) for i in order if is_edge(i, 0)]
    inside = []
    for i in sorted(filter(is_reached, order), key=lambda i: (-tables[i].y, -abs(tables[i].x - middle))):
        chair = round(360 / tables[i].seats)
        inside += [(i, turn) for turn in (0, chair, 360 - chair) if is_free(i, turn)][:1]
    edges = [(i, turn) for turn in (90, 270, 180) for i in order if is_edge(i, turn)]
    turns: dict[int, int] = {}
    for i, turn in front + inside + edges + [(i, 0) for i in order]:
        if len(turns) < wanted:
            turns.setdefault(i, turn)
    return [replace(table, open=1, turn=turns[i]) if i in turns else table for i, table in enumerate(tables)]


def round_tables(room: Room, spacing: float, program: Program, rules: Rules) -> Group:
    """Columns with the same number of tables or one less. Shorter columns stand between their neighbors, so no corner is empty."""
    width: float
    depth: float
    if room.size:
        depth, width = TENTS[room.size]
        cols, rows = round_grid(room.size, spacing, rules)
        cols = max(ceil(room.tables / rows), min(cols, room.tables, ceil(cols * room.tables / (cols * rows) + 0.5)))
    else:
        cols = max(1, min(room.tables, round(sqrt(room.tables * 1.5))))
        rows = ceil(room.tables / cols)
        width, depth = ((n - 1) * spacing + 2 * rules.round_edge for n in (cols, rows))
    step = min(spacing + 2, (width - 2 * rules.round_edge) // (cols - 1)) if cols > 1 else 0
    tables, seat = [], iter(room.seats)
    for col, count in enumerate(balanced(room.tables, cols)):
        # Columns are counted from the party side, rows from the front. So most tables keep their number when guests are added.
        x = width / 2 + ((cols - 1) / 2 - col) * step
        up = min(spacing + 2, (depth - 2 * rules.round_edge) // (count - 1)) if count > 1 else 0
        for line in range(count):
            y = depth / 2 + ((count - 1) / 2 - line) * up
            tables.append(Piece(numbered("table", room.number, col, line), "round-table", x, y, seats=next(seat)))
    return Group(tuple(tables), width, depth)


def long_tables(room: Room, spacing: float, program: Program, rules: Rules) -> Group:
    """Lines of tables that stand end to end, with a way after every few tables."""
    width: float
    depth: float
    if room.size:
        depth, width = TENTS[room.size]
        in_line, lines = long_grid(room.size, spacing, rules)
        lines = min(lines, room.tables, max(ceil(room.tables / in_line), 2))
    else:
        lines = max(1, round(sqrt(room.tables / 1.8)))
        in_line = ceil(room.tables / lines)
        width, depth = in_line * 8 + (in_line - 1) // rules.tables_in_a_row * rules.way + 4, (lines - 1) * spacing + 2 * rules.long_edge
    step = min(spacing + 2, (depth - 2 * rules.long_edge) // (lines - 1)) if lines > 1 else 0
    tables, seat = [], iter(room.seats)
    for line, count in enumerate(balanced(room.tables, lines)):
        y = depth / 2 + ((lines - 1) / 2 - line) * step
        length = count * 8 + (count - 1) // rules.tables_in_a_row * rules.way
        for i in range(count):
            x = width / 2 + length / 2 - 4 - i * 8 - i // rules.tables_in_a_row * rules.way
            tables.append(Piece(numbered("table", room.number, line, i), "long-table", x, y, seats=next(seat)))
    return Group(tuple(tables), width, depth)


def chair_rows(room: Room, guests: int, open_places: int, program: Program, rules: Rules) -> Group:
    """Two blocks of chairs with an aisle between them. Everybody looks to the left, where the stage is."""
    width: float
    depth: float
    if room.size:
        depth, width = TENTS[room.size]
        beside, _ = chair_grid(room.size, rules)
    else:
        beside = min(rules.seats_beside_aisle, max(2, ceil(sqrt(guests / 3))))
        width = ceil(guests / (2 * beside)) * rules.row_pitch + rules.way + 2
        depth = 4 * beside + rules.aisle + 7
    blocks = []
    for number, seats in enumerate(((guests + 1) // 2, guests // 2)):
        if not seats:
            continue
        lines = ceil(seats / beside)
        side = 1 if number == 0 else -1
        x = rules.way + lines * rules.row_pitch / 2
        y = depth / 2 + side * (rules.aisle / 2 + beside * rules.seat_pitch / 2)
        wheel = min(open_places - open_places // 2 if number == 0 else open_places // 2, (lines + 1) // 2)
        block = Piece(numbered("chairs", number), "chair-block", x, y, 270, seats=seats, open=wheel, chair=program.chair, cols=beside, rows=lines)
        blocks.append(block)
    return Group(tuple(blocks), width, depth)


def high_tables(room: Room, program: Program) -> Group:
    """A standing party: high tables for six people each."""
    width: float
    depth: float
    if room.size:
        depth, width = TENTS[room.size]
        cols, rows = standing_grid(room.size)
        cols = max(ceil(room.tables / rows), min(cols, room.tables, ceil(cols * room.tables / (cols * rows) + 0.5)))
    else:
        cols = max(1, round(sqrt(room.tables * 1.5)))
        rows = ceil(room.tables / cols)
        width, depth = ((n - 1) * HIGH_TABLE + 6 for n in (cols, rows))
    step = min(HIGH_TABLE + 3, (width - 6) // (cols - 1)) if cols > 1 else 0
    tables, seat = [], iter(room.seats)
    for col, count in enumerate(balanced(room.tables, cols)):
        x = width / 2 + ((cols - 1) / 2 - col) * step
        up = min(HIGH_TABLE + 3, (depth - 6) // (count - 1)) if count > 1 else 0
        for line in range(count):
            y = depth / 2 + ((count - 1) / 2 - line) * up
            tables.append(Piece(numbered("high-table", room.number, col, line), "cocktail-table", x, y, seats=next(seat)))
    return Group(tuple(tables), width, depth)


def dress(table: Piece, program: Program) -> Piece:
    """Chairs and cloth for a table."""
    cloth = {"round-table": "cloth-round-120", "long-table": "cloth-long-8", "cocktail-table": "cloth-cocktail"}.get(table.kind, "")
    return replace(table, chair="" if table.kind == "cocktail-table" else program.chair, cloth=cloth if program.cloths else "")


def tent_over(group: Group, room: Room, program: Program, rules: Rules) -> Group:
    """Puts the tent over its tables."""
    if not room.size:
        return Group(group.pieces, group.w, group.d, (group.w, group.d / 2))
    lanterns = TENTS[room.size][1] // 20 if program.lanterns else 0
    tent = Piece(
        numbered("tent", room.number), "tent", group.w / 2, group.d / 2, size=room.size,
        walls=walls_for(room.size, program.walls) if program.walls else 0, lanterns=lanterns, uplights=lanterns * 2 if program.uplights else 0,
    )  # fmt: skip
    return Group((tent, *group.pieces), group.w, group.d, (group.w, group.d / 2))


def dining(wishes: Wishes, program: Program, tents: tuple[str, ...], stacked: bool, rules: Rules) -> Group:
    """All places to sit or stand, under tents, on the ground or in a hall."""
    close = wishes.style == Style.SIMPLE
    guests, wheel = wishes.guests, wheelchair_places(wishes.guests, rules)
    if program.seating == Seating.ROWS:
        size = tents[0] if tents else ""
        room = Room(size, 0, [], 0)
        return tent_over(chair_rows(room, guests, wheel, program, rules), room, program, rules)

    seats_each = PEOPLE_AT_HIGH_TABLE if program.seating == Seating.STANDING else rules.seats_per_table
    count = ceil(guests / seats_each)
    seats = share(guests, count)
    groups, used = [], 0
    spaces = [capacity(size, program.seating, close, rules) for size in tents] or [count]
    for number, space in enumerate(spaces):
        # Larger tents get more tables, and no tent gets more than it can hold.
        left_space = sum(spaces[number + 1 :])
        tables = min(space, max(count - used - left_space, ceil((count - used) * space / (space + left_space))))
        if not tables:
            continue
        size = tents[number] if tents else ""
        room = Room(size, tables, seats[used : used + tables], number)
        used += tables
        if program.seating == Seating.ROUND:
            group = round_tables(room, rules.round_spacing_min if close else rules.round_spacing, program, rules)
        elif program.seating == Seating.LONG:
            group = long_tables(room, rules.long_spacing_min if close else rules.long_spacing, program, rules)
        else:
            group = high_tables(room, program)
        part = ceil(wheel * tables / count)
        pieces = tuple(dress(piece, program) for piece in with_wheelchairs(list(group.pieces), part))
        groups.append(tent_over(replace(group, pieces=pieces), room, program, rules))
    # The largest tent is in front, next to the party side.
    if stacked:
        whole = column(groups[::-1], rules.tent_gap, "end")
        return replace(whole, anchor=(whole.w, whole.d - groups[0].d / 2))
    whole = row(groups[::-1], rules.tent_gap, "end")
    return replace(whole, anchor=(whole.w, whole.d - groups[0].d / 2))


# ---------------------------------------------------------------- the party side


def dance_floor(guests: int, style: Style, rules: Rules) -> Piece:
    panels = max(9, ceil(guests * rules.dance_sqft(style) / 16))
    sizes = [(cols, rows) for cols in range(3, 13) for rows in range(3, cols + 1) if cols * rows >= panels and cols <= rows * 1.7]
    cols, rows = min(sizes, key=lambda size: (size[0] * size[1], size[0] - size[1]))
    return Piece("dance-floor", "dance-floor", cols=cols, rows=rows)


def stage(program: Program, guests: int) -> Piece:
    if program.music == MUSIC_SPEECH:
        cols, rows, backdrop = (3, 2, 2) if guests > 150 else (2, 2, 1)
    else:
        cols, rows, backdrop = (4, 3, 3) if guests > 200 else (3, 2, 2) if guests > 60 else (2, 2, 1)
    return Piece("stage", "stage", cols=cols, rows=rows, walls=backdrop, open=1 if program.ramp else 0)


def music_and_dance(program: Program, guests: int, style: Style, rules: Rules) -> Group:
    """The music stands directly behind the dance floor."""
    groups = []
    if program.music == MUSIC_DJ:
        groups.append(one(Piece("dj", "dj")))
    elif program.music and not program.stage_faces_tables:
        groups.append(one(stage(program, guests)))
    if program.dance:
        floor = dance_floor(guests, style, rules)
        if program.lights:
            w, d = floor.cols * 4 + 4, floor.rows * 4 + 4
            frame = Piece("lights", "light-frame", w / 2, d / 2, cols=w, rows=d)
            groups.append(Group((floor.at(w / 2, d / 2), frame), w, d))
        else:
            groups.append(margin(one(floor), side=1, back=1))
    return column(groups, 1, "middle")


def bars(program: Program, guests: int) -> list[Group]:
    """One counter for 60 guests, at most three in one bar. In front of each bar 4 ft stay free."""
    counters = min(6, ceil(guests / 60))
    numbers = share(counters, ceil(counters / 3))
    stools = "stool-bar" if program.stools else ""
    return [margin(one(Piece(numbered("bar", i), "bar", cols=cols, chair=stools)), front=2) for i, cols in enumerate(numbers)]


def buffet(guests: int) -> list[Group]:
    """One counter of 8 ft for 40 guests, at most four in a line."""
    counters = max(1, ceil(guests / 40))
    return [one(Piece(numbered("buffet", i), "buffet", cols=cols)) for i, cols in enumerate(share(counters, ceil(counters / 4)))]


def cocktail_grid(program: Program, guests: int, cols: int) -> Group:
    """High tables in a grid. Heaters take some of the places, but never beside the tent on the left."""
    if not program.high_tables or program.seating == Seating.STANDING:
        return EMPTY
    count = max(2, min(12, ceil(guests / program.high_tables)))
    warm = program.heaters * (2 if guests > 150 else 1)
    cell = 10.0 if program.umbrellas else HIGH_TABLE
    total = count + warm
    cols, rows = min(cols, total), ceil(total / min(cols, total))
    cells = []
    for i in range(total):
        line, place = divmod(i, cols)
        x = (cols - min(cols, total - line * cols)) * cell / 2 + (place + 0.5) * cell
        cells.append((x, (line + 0.5) * cell))
    right = sorted(cells, key=lambda place: (-place[0], place[1]))
    warm_cells = right[:rows][:: max(1, rows // max(1, warm))][:warm]
    warm_cells += [place for place in right if place not in warm_cells][: warm - len(warm_cells)]
    size = "umbrella" if program.umbrellas else ""
    tables = [place for place in cells if place not in warm_cells]
    high = [dress(Piece(numbered("cocktail", i), "cocktail-table", x, y, size=size), program) for i, (x, y) in enumerate(tables)]
    heaters = [Piece(numbered("heater", i), "single", x, y, size="heater") for i, (x, y) in enumerate(warm_cells)]
    return Group((*high, *heaters), cols * cell, rows * cell)


def lounges(program: Program, guests: int) -> list[Group]:
    count = min(3, ceil(guests / 100)) if program.lounge else 0
    return [one(Piece(numbered("lounge", i), "lounge")) for i in range(count)]


def party_side(program: Program, wishes: Wishes, rules: Rules, depth: float) -> Group:
    """Music, dance floor, bar, high tables and lounge. Several arrangements are tried, and the most compact one wins."""
    guests = wishes.guests
    music = music_and_dance(program, guests, wishes.style, rules)
    bar = bars(program, guests)
    sofas = lounges(program, guests)
    tried = []
    for cols in (2, 3, 4):
        tables = cocktail_grid(program, guests, cols)
        # High tables and sofas in one column beside the music, below the bar
        tried.append(row([music, column([*bar, *sofas, tables], 3, "middle")], 4))
        # Everything below the dance floor, the bar beside the music
        tried.append(column([row([music, column(bar, 2)], 4), row([*sofas, tables], 3, "middle")], 3, "middle"))
        # Bars in one line
        tried.append(column([music, row(bar, 4), row([*sofas, tables], 3, "middle")], 3, "middle"))
    return min(tried, key=lambda group: group.w * max(group.d, depth) + 40 * max(0, group.d - depth))


def whole_event(wishes: Wishes, program: Program, tents: tuple[str, ...], stacked: bool, party_in_front: bool, rules: Rules) -> Group:
    ring = rules.tent_ring if tents else rules.way
    eating = dining(wishes, program, tents, stacked, rules)
    anchor = eating.anchor
    if program.music and program.stage_faces_tables:
        show = one(replace(stage(program, wishes.guests), turn=270))
        eating = row([show, eating], ring, "middle")
        # The anchor stays on the edge between tables and party, in the middle of the largest tent.
        anchor = (eating.w, anchor[1] + _shift(eating.d - dining(wishes, program, tents, stacked, rules).d, "middle"))
        eating = replace(eating, anchor=anchor)
    food = row(buffet(wishes.guests), 4)
    spare = spare_chairs(wishes, program, rules)
    if party_in_front:
        party = party_side(program, wishes, rules, 0)
        return column([eating, row([column([food, spare], 3), party], 5)], ring, "end")
    party = party_side(program, wishes, rules, eating.d)
    left = column([eating, row([spare, food], 4, "middle")], ring, "end")
    return row([left, party], ring)


def spare_chairs(wishes: Wishes, program: Program, rules: Rules) -> Group:
    """Wheelchair places have no chair. The chairs come along anyway, for everybody who does not need the place."""
    count = 0 if program.seating == Seating.STANDING else wheelchair_places(wishes.guests, rules)
    if not count:
        return EMPTY
    return one(Piece("spare-chairs", "chair-stack", seats=min(count, 4 * CHAIRS_PER_STACK), chair=program.chair))


# ---------------------------------------------------------------- the drawing


class NoTent(Exception):
    """No set of up to three of the given tents is large enough."""


def candidates(wishes: Wishes, program: Program, rules: Rules, tents: Mapping[str, int] | None) -> Iterator[Group]:
    """All arrangements worth trying, the usual one first."""
    if wishes.cover != Cover.TENT:
        choices: Sequence[tuple[str, ...]] = [()]
    elif program.seating == Seating.ROWS:
        choices = [sizes for sizes in tent_choices(wishes.guests, program.seating, False, rules) if len(sizes) == 1]
    else:
        each = PEOPLE_AT_HIGH_TABLE if program.seating == Seating.STANDING else rules.seats_per_table
        choices = tent_choices(ceil(wishes.guests / each), program.seating, wishes.style == Style.SIMPLE, rules)
    if tents is not None:
        choices = [sizes for sizes in choices if all(sizes.count(size) <= tents.get(size, 0) for size in sizes)]
        if not choices:
            raise NoTent
    for sizes in choices[: 1 if wishes.yard is None else 8]:
        for stacked in (True, False) if len(sizes) > 1 else (True,):
            for in_front in (False, True):
                yield whole_event(wishes, program, sizes, stacked, in_front, rules)


def too_large(group: Group, yard: tuple[float, float]) -> float:
    return max(0, group.w - yard[0]) + max(0, group.d - yard[1])


def draw(wishes: Wishes, rules: Rules = DEFAULT_RULES, tents: Mapping[str, int] | None = None) -> Drawing:
    """The complete event. With a yard, the first arrangement that fits into it, or the one that comes closest.

    `tents` says how many tents of each size may be used, for example only the free ones of a day.
    """
    program = program_for(wishes.kind, wishes.style, wishes.cover, wishes.seating)
    if wishes.yard is None:
        best = next(candidates(wishes, program, rules, tents))
        return Drawing([_on_grid(piece, best) for piece in best.pieces])
    best, overflow = EMPTY, float("inf")
    ropes = rules.tent_ring if wishes.cover == Cover.TENT else 0
    for group in candidates(wishes, program, rules, tents):
        group = margin(group, back=ropes, side=ropes)
        for version in (group, quarter_turn(group)):
            over = too_large(version, wishes.yard)
            if over < overflow:
                best, overflow = version, over
        if not overflow:
            break
    pieces = [_on_grid(piece, best) for piece in best.pieces]
    middle = (round(best.w / 2 - best.anchor[0]), round(best.d / 2 - best.anchor[1]))
    return Drawing(pieces, Yard(*wishes.yard, *middle))


def _on_grid(piece: Piece, group: Group) -> Piece:
    """The anchor becomes the point 0, 0 of the sheet, and pieces lie on half feet."""
    return piece.at(round((piece.x - group.anchor[0]) * 2) / 2, round((piece.y - group.anchor[1]) * 2) / 2)


def rotate_piece(piece: Piece, around: tuple[float, float], by: int) -> Piece:
    x, y = turned(piece.x - around[0], piece.y - around[1], by)
    return piece.at(around[0] + x, around[1] + y, piece.turn + by)
