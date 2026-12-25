"""What the public pages say about a rental item: how many somebody needs, and on which days it is free."""

from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

from app.data.pictures import GOES_WITH, WITH_A_TENT
from app.domain.planning.layout import Wishes, capacity, draw
from app.domain.planning.pieces import bill
from app.domain.planning.rules import FEWEST_GUESTS, MOST_GUESTS, TENTS, EventKind, Seating, Style
from app.domain.prices import usual_days
from app.domain.stock_days import use_of
from app.models import Item
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.stock import stock_between
from app.services.stock_view import level

WEEKS = 6
# The kind of event in which an item has its usual work. Everything else is counted in a garden wedding.
GALA, PICNIC, FESTIVAL = EventKind.EVENING_GALA, EventKind.COMPANY_PICNIC, EventKind.SCHOOL_FESTIVAL
USUAL = {
    "umbrella": PICNIC, "table-long-8": PICNIC, "chair-folding": FESTIVAL, "chair-resin": EventKind.CONFERENCE_LUNCH, "stage-deck": GALA,
    "stage-steps": GALA, "stage-backdrop": GALA, "side-wall": GALA, "heater": GALA, "lantern-set": GALA, "uplight": GALA,
    "cloth-long-8": EventKind.BACKYARD_BIRTHDAY,
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class FreeDay:
    day: date
    free: int
    level: str  # free, tight or full
    is_past: bool = False


def free_weeks(ctx: Context, item: Item, weeks: int = WEEKS) -> list[list[FreeDay]]:
    """Weeks from Monday to Sunday. A day counts as free when the pieces are free from the delivery to the last day of cleaning."""
    monday = ctx.today - timedelta(days=ctx.today.weekday())
    days = [monday + timedelta(days=i) for i in range(weeks * 7)]
    uses = {day: use_of(item.id, 1, *usual_days(day), item.cleaning_days) for day in days}
    stock = stock_between(ctx, [item.id], uses[days[0]].first_day, uses[days[-1]].last_day)
    found = []
    for day, use in uses.items():
        length = (use.last_day - use.first_day).days + 1
        rows = [stock[(item.id, use.first_day + timedelta(days=i))] for i in range(length)]
        free = max(0, min(row.free for row in rows))
        found.append(FreeDay(day, free, level(free, item.owned), day <= ctx.today))
    return [found[i : i + 7] for i in range(0, len(found), 7)]


@dataclass(frozen=True, slots=True)
class Need:
    count: int
    words: str
    kind: EventKind
    other: Item | None = None  # A better tent for this number of guests


def usual_event(ctx: Context, kind: EventKind, guests: int, style: Style) -> dict[str, int]:
    return bill(draw(Wishes(kind, guests, style), ctx.terms.planning).pieces)


def need(ctx: Context, item: Item, guests: int) -> Need:
    """How many pieces the planner would take. So this page and the plan always give the same answer."""
    guests = min(max(guests, FEWEST_GUESTS), MOST_GUESTS)
    items, kind = load_catalog(ctx).items, USUAL.get(item.code, EventKind.GARDEN_WEDDING)
    counts = usual_event(ctx, kind, guests, Style.CLASSIC)
    if item.code.startswith("tent-"):
        tents = {code: count for code, count in counts.items() if code.startswith("tent-")}
        if item.code in tents:
            count = tents[item.code]
            return Need(count, f"For {guests} guests we would take this tent{'' if count == 1 else f' {count} times'}.", kind)
        code, count = max(tents.items(), key=lambda pair: TENTS[pair[0].removeprefix("tent-")])
        name = items[code].name if code in items else code
        return Need(0, f"For {guests} guests we would take another one: {'' if count == 1 else f'{count} × '}{name}.", kind, items.get(code))
    count = counts.get(item.code) or usual_event(ctx, kind, guests, Style.FULL).get(item.code, 0)
    if not count and item.guests_per_piece:
        count = ceil(guests / float(item.guests_per_piece))
    return Need(count, f"For {guests} guests we usually plan {count}." if count else "", kind)


def goes_with(ctx: Context, item: Item) -> list[Item]:
    """Things that people take together with this one."""
    catalog = load_catalog(ctx)
    codes = GOES_WITH.get(item.code) or (WITH_A_TENT if item.code.startswith("tent-") else ())
    known = [catalog.items[code] for code in codes if code in catalog.items and catalog.items[code].is_active]
    others = [other for other in catalog.items.values() if other.group_id == item.group_id and other.id != item.id and other.is_active]
    return (known or others)[:3]


@dataclass(frozen=True, slots=True)
class TentRow:
    item: Item
    comfortable: int
    close: int
    long_tables: int
    rows_of_chairs: int
    standing: int


def tent_table(ctx: Context) -> list[TentRow]:
    """How many guests fit into every tent, by the rules that also draw the plans."""
    rules, rows = ctx.terms.planning, []
    for item in load_catalog(ctx).items.values():
        size = item.code.removeprefix("tent-")
        if size not in TENTS or not item.is_active:
            continue
        seats = rules.seats_per_table
        rows.append(TentRow(
            item, capacity(size, Seating.ROUND, False, rules) * seats, capacity(size, Seating.ROUND, True, rules) * seats,
            capacity(size, Seating.LONG, False, rules) * seats, capacity(size, Seating.ROWS, False, rules), capacity(size, Seating.STANDING, False, rules) * 6,
        ))  # fmt: skip
    return rows
