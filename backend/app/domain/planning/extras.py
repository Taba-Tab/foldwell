"""Puts the things that a customer asks for onto a finished drawing: other chairs, a stage, four heaters.

What is already there in the wished number stays as it is. What finds no free place is reported and never squeezed in.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace

from app.domain.planning.adjust import free_id
from app.domain.planning.check import find_place
from app.domain.planning.layout import Yard, bars, buffet, dance_floor, stage
from app.domain.planning.pieces import SEATED, Models, Piece, bill, body, dress, walls_for
from app.domain.planning.programs import MUSIC_BAND, Program
from app.domain.planning.rules import DEFAULT_RULES, TENTS, Rules, Seating, Style
from app.domain.planning.shapes import bounds, gap


@dataclass(frozen=True, slots=True)
class Extra:
    code: str
    quantity: int = 0  # 0 when nobody has said how many
    wanted: bool = True  # False for "we bring our own chairs"


CHAIRS = {"chair-resin", "chair-chiavari", "chair-folding"}
CLOTHS = {"round-table": "cloth-round-120", "long-table": "cloth-long-8", "cocktail-table": "cloth-cocktail"}
TABLES = {"table-round-60": Seating.ROUND, "table-round-48": Seating.ROUND, "table-long-8": Seating.LONG, "table-long-6": Seating.LONG}
PARTY = {"dance-floor", "bar", "cocktail-table", "lounge", "dj"}
MOST_SINGLES = 24
# So many come when nobody has said a number
USUAL = {"heater": 2, "umbrella": 2, "fan": 2, "light-post": 2, "drink-tub": 2, "shade-sail": 1}


def seating_for(extras: Iterable[Extra], guests: int) -> Seating | None:
    """Round or long tables, when the customer asks for one of them and means the tables for all guests."""
    wanted = {TABLES[extra.code] for extra in extras if extra.code in TABLES and extra.wanted and not _only_a_few(extra, guests)}
    return wanted.pop() if len(wanted) == 1 else None


def _only_a_few(extra: Extra, guests: int) -> bool:
    return 0 < extra.quantity * 8 < guests / 2


def with_extras(
    pieces: list[Piece], extras: list[Extra], guests: int, yard: Yard | None = None, rules: Rules = DEFAULT_RULES, models: Models | None = None
) -> tuple[list[Piece], list[str]]:  # fmt: skip
    """The new drawing, and the codes of everything that could not be placed."""
    sheet = Sheet(pieces, guests, yard, rules, models or {})
    order = list(WAYS)
    for extra in sorted(extras, key=lambda extra: order.index(extra.code) if extra.code in order else len(order)):
        # A chair that the owner has added goes to the tables, like our own chairs.
        way = Sheet.chairs if sheet.models.get(extra.code) in CHAIRS else WAYS.get(extra.code, Sheet.singles)
        if not way(sheet, extra):
            sheet.left_out.append(extra.code)
    return sheet.pieces, sheet.left_out


class Sheet:
    """The drawing while things are added to it. Every way says whether the wish is fulfilled."""

    def __init__(self, pieces: list[Piece], guests: int, yard: Yard | None, rules: Rules, models: Models) -> None:
        self.pieces, self.guests, self.yard, self.rules, self.models = list(pieces), guests, yard, rules, models
        self.left_out: list[str] = []

    def of(self, *kinds: str) -> list[Piece]:
        return [piece for piece in self.pieces if piece.kind in kinds]

    def change(self, kinds: Iterable[str], new: Callable[[Piece], Piece]) -> bool:
        found = [piece.id for piece in self.pieces if piece.kind in set(kinds)]
        self.pieces = [new(piece) if piece.id in found else piece for piece in self.pieces]
        return bool(found)

    def remove(self, *kinds: str) -> bool:
        self.pieces = [piece for piece in self.pieces if piece.kind not in kinds]
        return True

    def put(self, name: str, piece: Piece, far: int = 60) -> bool:
        """At the nearest free place beside the party."""
        x, y = self.heart()
        new = replace(piece, id=free_id(name, self.pieces)).at(x, y)
        found = find_place(dress(new, self.models), self.on_paper(), self.yard, self.rules, far=far)
        if found:
            self.pieces.append(new.at(found.x, found.y))
        return found is not None

    def on_paper(self) -> list[Piece]:
        return [dress(piece, self.models) for piece in self.pieces]

    def heart(self) -> tuple[float, float]:
        """The middle of dance floor, bar and high tables, or a place to the right of everything."""
        party = self.of(*PARTY)
        if party:
            return round(sum(piece.x for piece in party) / len(party)), round(sum(piece.y for piece in party) / len(party))
        edges = [bounds(body(piece)) for piece in self.on_paper()] or [(0.0, 0.0, 0.0, 0.0)]
        return round(max(edge[2] for edge in edges) + 8), round((min(edge[1] for edge in edges) + max(edge[3] for edge in edges)) / 2)

    def make_room(self, kind: str) -> None:
        """A piece that has grown moves to the nearest place where nothing is in its way."""
        for piece in self.of(kind):
            better = find_place(piece, self.on_paper(), self.yard, self.rules, far=30)
            if better and (better.x, better.y) != (piece.x, piece.y):
                self.pieces = [better if other.id == piece.id else other for other in self.pieces]

    # ------------------------------------------------ things that change what is there

    def chairs(self, extra: Extra) -> bool:
        if not extra.wanted:
            self.remove("chair-stack")
            return self.change(SEATED, lambda piece: replace(piece, chair=""))
        self.change([*SEATED, "chair-stack"], lambda piece: replace(piece, chair=extra.code))
        spare = extra.quantity - bill(self.pieces).get(extra.code, 0)
        return spare <= 0 or self.put("spare", Piece("", "chair-stack", seats=min(spare, 200), chair=extra.code))

    def cloths(self, extra: Extra) -> bool:
        return self.change(CLOTHS, lambda piece: replace(piece, cloth=CLOTHS[piece.kind] if extra.wanted else ""))

    def runners(self, extra: Extra) -> bool:
        return self.change(["long-table"], lambda piece: replace(piece, cloth="runner" if extra.wanted else ""))

    def lanterns(self, extra: Extra) -> bool:
        def hang(tent: Piece) -> Piece:
            usual = max(tent.lanterns, TENTS[tent.size][1] // 20)
            return replace(tent, lanterns=0 if not extra.wanted else min(8, share(extra.quantity, len(self.of("tent")))) if extra.quantity else usual)

        return self.change(["tent"], hang)

    def uplights(self, extra: Extra) -> bool:
        def light(tent: Piece) -> Piece:
            usual = max(tent.uplights, TENTS[tent.size][1] // 10)
            return replace(tent, uplights=0 if not extra.wanted else min(24, share(extra.quantity, len(self.of("tent")))) if extra.quantity else usual)

        return self.change(["tent"], light)

    def walls(self, extra: Extra) -> bool:
        """Three sides, so that the side to the party stays open."""
        return self.change(["tent"], lambda tent: replace(tent, walls=walls_for(tent.size, 3) if extra.wanted else 0))

    # ------------------------------------------------ whole pieces

    def tables(self, extra: Extra) -> bool:
        """Tables for all guests were chosen before the drawing, in the large sizes. Only a few more come one by one."""
        if _only_a_few(extra, self.guests):
            return self.singles(extra)
        return bool(self.of({"table-round-60": "round-table", "table-long-8": "long-table"}.get(extra.code, "")))

    def dance(self, extra: Extra) -> bool:
        if not extra.wanted:
            return self.remove("dance-floor")
        return bool(self.of("dance-floor")) or self.put("dance-floor", dance_floor(self.guests, Style.CLASSIC, self.rules))

    def stage(self, extra: Extra) -> bool:
        if not extra.wanted:
            return self.remove("stage")
        return bool(self.of("stage")) or self.put("stage", stage(Program(Seating.ROUND, "", music=MUSIC_BAND), self.guests))

    def ramp(self, extra: Extra) -> bool:
        if not self.change(["stage"], lambda piece: replace(piece, open=1 if extra.wanted else 0)):
            return self.singles(extra)
        self.make_room("stage")
        return True

    def lights(self, extra: Extra) -> bool:
        if not extra.wanted:
            return self.remove("light-frame")
        floor = next(iter(self.of("dance-floor")), None)
        frame = Piece("", "light-frame", cols=floor.cols * 4 + 4 if floor else 24, rows=floor.rows * 4 + 4 if floor else 24)
        if self.of("light-frame"):
            return True
        if floor:
            self.pieces.append(replace(frame, id=free_id("lights", self.pieces)).at(floor.x, floor.y, floor.turn))
            return True
        return self.put("lights", frame)

    def lounge(self, extra: Extra) -> bool:
        if not extra.wanted:
            return self.remove("lounge")
        wanted = min(4, extra.quantity) if extra.code == "sofa" and extra.quantity else 1
        return all(self.put("lounge", Piece("", "lounge")) for _ in range(wanted - len(self.of("lounge"))))

    def bar(self, extra: Extra) -> bool:
        if not extra.wanted:
            return self.remove("bar")
        usual = bars(Program(Seating.ROUND, ""), self.guests)[0].pieces[0]
        return all(self.put("bar", replace(usual, chair="")) for _ in range(min(4, max(1, extra.quantity)) - len(self.of("bar"))))

    def stools(self, extra: Extra) -> bool:
        if extra.wanted and not self.of("bar"):
            self.bar(replace(extra, quantity=1))
        return self.change(["bar"], lambda piece: replace(piece, chair="stool-bar" if extra.wanted else ""))

    def buffet(self, extra: Extra) -> bool:
        if not extra.wanted:
            return self.remove("buffet")
        return bool(self.of("buffet")) or all(self.put("buffet", group.pieces[0]) for group in buffet(self.guests))

    def high_tables(self, extra: Extra) -> bool:
        if not extra.wanted:
            return self.remove("cocktail-table")
        there = self.of("cocktail-table")
        pattern = there[0] if there else Piece("", "cocktail-table", cloth="cloth-cocktail" if any(piece.cloth for piece in self.pieces) else "")
        wanted = extra.quantity or len(there) or max(2, min(12, self.guests // 30))
        return all(self.put("cocktail", replace(pattern, seats=0, open=0)) for _ in range(min(MOST_SINGLES, wanted - len(there))))

    def umbrellas(self, extra: Extra) -> bool:
        """First on the high tables that stand far enough from a heater, then between them."""
        if not extra.wanted:
            self.change(["cocktail-table"], lambda piece: replace(piece, size=""))
            return self.singles(extra)
        missing = (extra.quantity or USUAL[extra.code]) - bill(self.pieces).get(extra.code, 0)
        heaters = [body(piece) for piece in self.of("single") if piece.size == "heater"]
        bare = [piece for piece in self.of("cocktail-table") if not piece.size and all(gap(body(piece), heater) >= self.rules.heater_gap for heater in heaters)]
        chosen = {piece.id for piece in bare[: max(0, missing)]}
        self.pieces = [replace(piece, size="umbrella") if piece.id in chosen else piece for piece in self.pieces]
        return self.singles(extra)

    def singles(self, extra: Extra) -> bool:
        if not extra.wanted:
            self.pieces = [piece for piece in self.pieces if piece.kind != "single" or piece.size != extra.code]
            return True
        missing = (extra.quantity or USUAL.get(extra.code, 1)) - bill(self.pieces).get(extra.code, 0)
        return missing <= MOST_SINGLES and all(self.put(extra.code, Piece("", "single", size=extra.code)) for _ in range(missing))


def share(total: int, parts: int) -> int:
    return -(-total // max(1, parts))


# The way for each item. What only changes the look comes first, then the large pieces, then the small ones.
WAYS: Mapping[str, Callable[[Sheet, Extra], bool]] = {
    **dict.fromkeys(sorted(CHAIRS), Sheet.chairs),
    **dict.fromkeys(("cloth-round-120", "cloth-long-8", "cloth-cocktail", "napkin-set"), Sheet.cloths),
    "runner": Sheet.runners,
    "lantern-set": Sheet.lanterns,
    "uplight": Sheet.uplights,
    "side-wall": Sheet.walls,
    **dict.fromkeys(("stage-deck", "stage-steps", "stage-backdrop"), Sheet.stage),
    "access-ramp": Sheet.ramp,
    "dance-panel": Sheet.dance,
    "string-50": Sheet.lights,
    **dict.fromkeys(("sofa", "armchair", "table-coffee"), Sheet.lounge),
    "bar-counter": Sheet.bar,
    "stool-bar": Sheet.stools,
    **dict.fromkeys(("buffet-counter", "chafing-dish"), Sheet.buffet),
    "table-cocktail": Sheet.high_tables,
    **dict.fromkeys(TABLES, Sheet.tables),
    "umbrella": Sheet.umbrellas,
}
