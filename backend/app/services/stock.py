"""What is free, and how orders take it.

There is one row per item and day. Everybody who wants to take or give back pieces locks these rows first, always in the
order item, day. So two customers can never both get the last tent, and they can never wait for each other in a circle.
Behind the lock stands a check constraint: even without the lock the database refuses more than the company owns.

The order of all locks in the whole app is: order, hold, item, stock day, counter.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import BigInteger, Date, Integer, bindparam, func, select, text
from sqlalchemy.dialects.postgresql import ARRAY

from app.domain.stock_days import Use, changes, days_between, use_of
from app.models import Item, Order, Refusal, Reservation, ReservationState, StockChange, StockChangeKind, StockDay
from app.services.catalog import load_catalog
from app.services.context import Context

Key = tuple[int, date]


@dataclass(frozen=True, slots=True)
class DayStock:
    owned: int = 0
    held: int = 0
    booked: int = 0
    repair: int = 0
    partner: int = 0

    @property
    def free(self) -> int:
        return self.owned + self.partner - self.held - self.booked - self.repair


@dataclass(frozen=True, slots=True)
class Shortage:
    item_id: int
    code: str
    name: str
    wanted: int
    free: int
    day: date


def uses_for(ctx: Context, counts: Mapping[str, int], delivery_day: date, pickup_day: date) -> list[Use]:
    """What a list of pieces needs, item by item, with the days for cleaning."""
    items = load_catalog(ctx).items
    return [use_of(items[code].id, count, delivery_day, pickup_day, items[code].cleaning_days) for code, count in counts.items() if count > 0]


# ---------------------------------------------------------------- reading


def stock_between(ctx: Context, item_ids: Iterable[int], first: date, last: date) -> dict[Key, DayStock]:
    """The stock of every day. Days without a row have no orders yet, so they are worked out from the catalog."""
    ids = sorted(set(item_ids))
    days = days_between(first, last)
    owned = {row.id: row.owned for row in ctx.db.execute(select(Item.id, Item.owned).where(Item.id.in_(ids)))}
    found: dict[Key, DayStock] = {(item_id, day): DayStock(owned.get(item_id, 0)) for item_id in ids for day in days}
    for change in ctx.db.scalars(
        select(StockChange).where(StockChange.item_id.in_(ids), StockChange.ended_at.is_(None), StockChange.kind != StockChangeKind.OWNED)
    ):
        for day in days_between(max(first, change.first_day or first), min(last, change.last_day or last)):
            old = found[(change.item_id, day)]
            repair = change.quantity if change.kind == StockChangeKind.REPAIR else 0
            partner = change.quantity if change.kind == StockChangeKind.PARTNER else 0
            found[(change.item_id, day)] = DayStock(old.owned, 0, 0, old.repair + repair, old.partner + partner)
    for row in ctx.db.scalars(select(StockDay).where(StockDay.item_id.in_(ids), StockDay.day.between(first, last))):
        found[(row.item_id, row.day)] = DayStock(row.owned, row.held, row.booked, row.repair, row.partner)
    return found


def shortages(ctx: Context, uses: Sequence[Use], own: Sequence[Use] = (), event_date: date | None = None) -> list[Shortage]:
    """What is not free. Pieces that the order already has (`own`) count as free. A look only, nothing is locked."""
    if not uses:
        return []
    first, last = min(use.first_day for use in uses), max(use.last_day for use in uses)
    stock = stock_between(ctx, [use.item_id for use in uses], first, last)
    mine = changes([], own)
    return _missing(ctx, uses, {key: value.free + mine.get(key, 0) for key, value in stock.items()}, event_date)


def _missing(ctx: Context, uses: Sequence[Use], free: Mapping[Key, int], event_date: date | None) -> list[Shortage]:
    """The worst day of every item that is not free. Two uses of the same item count together.

    If several days are equally bad, the day of the event counts, because this is the day that a customer thinks of.
    """
    by_id = load_catalog(ctx).by_id
    worst: dict[int, tuple[tuple[int, bool, date], int]] = {}
    for (item_id, day), quantity in changes([], uses).items():
        rank = (max(0, free[(item_id, day)]), day != event_date, day)
        if rank[0] < quantity and (item_id not in worst or rank < worst[item_id][0]):
            worst[item_id] = rank, quantity
    return [
        Shortage(item_id, by_id[item_id].code, by_id[item_id].name, quantity, left, day) for item_id, ((left, _, day), quantity) in sorted(worst.items())
    ]


# ---------------------------------------------------------------- taking and giving back

KEYS = "unnest(CAST(:items AS bigint[]), CAST(:days AS date[])) AS wanted(item_id, day)"
CREATE_DAYS = text(f"""
    INSERT INTO stock_day (workspace_id, item_id, day, owned, repair, partner)
    SELECT item.workspace_id, item.id, wanted.day, item.owned,
      COALESCE(sum(c.quantity) FILTER (WHERE c.kind = 'repair'), 0), COALESCE(sum(c.quantity) FILTER (WHERE c.kind = 'partner'), 0)
    FROM {KEYS}
    JOIN item ON item.workspace_id = :workspace AND item.id = wanted.item_id
    LEFT JOIN stock_change c ON c.workspace_id = item.workspace_id AND c.item_id = item.id AND c.ended_at IS NULL
      AND c.kind <> 'owned' AND wanted.day BETWEEN c.first_day AND c.last_day
    GROUP BY item.workspace_id, item.id, wanted.day, item.owned
    ORDER BY item.id, wanted.day
    ON CONFLICT DO NOTHING
""").bindparams(bindparam("items", type_=ARRAY(BigInteger)), bindparam("days", type_=ARRAY(Date)))  # noqa: S608
WRITE_DAYS = text("""
    UPDATE stock_day SET held = stock_day.held + change.held, booked = stock_day.booked + change.booked
    FROM unnest(CAST(:items AS bigint[]), CAST(:days AS date[]), CAST(:held AS int[]), CAST(:booked AS int[])) AS change(item_id, day, held, booked)
    WHERE stock_day.workspace_id = :workspace AND stock_day.item_id = change.item_id AND stock_day.day = change.day
""").bindparams(
    bindparam("items", type_=ARRAY(BigInteger)), bindparam("days", type_=ARRAY(Date)), bindparam("held", type_=ARRAY(Integer)),
    bindparam("booked", type_=ARRAY(Integer)),
)  # fmt: skip


def lock_days(ctx: Context, keys: Iterable[Key]) -> dict[Key, DayStock]:
    """Creates missing rows and locks all of them, in the same order for everybody."""
    ordered = sorted(set(keys))
    if not ordered:
        return {}
    items, days = [key[0] for key in ordered], [key[1] for key in ordered]
    # The owner cannot change the number of pieces while a booking reads it. Bookings do not block each other here.
    ctx.db.execute(select(Item.id).where(Item.id.in_(set(items))).order_by(Item.id).with_for_update(read=True))
    ctx.db.execute(CREATE_DAYS, {"workspace": ctx.workspace_id, "items": items, "days": days})
    wanted = (
        func.unnest(bindparam("lock_items", items, ARRAY(BigInteger)), bindparam("lock_days", days, ARRAY(Date)))
        .table_valued("item_id", "day")
        .render_derived("wanted")
    )
    rows = ctx.db.execute(
        select(StockDay.item_id, StockDay.day, StockDay.owned, StockDay.held, StockDay.booked, StockDay.repair, StockDay.partner)
        .join(wanted, (StockDay.item_id == wanted.c.item_id) & (StockDay.day == wanted.c.day))
        .where(StockDay.workspace_id == ctx.workspace_id)
        .order_by(StockDay.item_id, StockDay.day)
        .with_for_update(of=StockDay)
    )
    return {(row.item_id, row.day): DayStock(row.owned, row.held, row.booked, row.repair, row.partner) for row in rows}


def lock_and_check(ctx: Context, uses: Sequence[Use], event_date: date) -> list[Shortage]:
    """What is not free, checked under the lock. Until the end of the transaction nobody else can take these pieces."""
    return _missing(ctx, uses, {key: day.free for key, day in lock_days(ctx, changes([], uses)).items()}, event_date)


def reservations(ctx: Context, order_id: int) -> list[Reservation]:
    rows = select(Reservation).where(Reservation.order_id == order_id, Reservation.state != ReservationState.RELEASED).order_by(Reservation.item_id)
    return list(ctx.db.scalars(rows))


def uses_of(ctx: Context, order_id: int) -> list[Use]:
    """What the order has at the moment, held or booked."""
    return [_use(row) for row in reservations(ctx, order_id)]


def reserve(ctx: Context, order: Order, uses: Sequence[Use], state: ReservationState, event_date: date | None = None) -> list[Shortage]:
    """Gives the order exactly these pieces instead of what it had before. All or nothing.

    The caller has locked the order. If something is missing, nothing changes and the list says what. `event_date` is the
    new day of an order that is about to move.
    """
    old = reservations(ctx, order.id)
    before = {kind: changes([], [_use(row) for row in old if row.state == kind]) for kind in (ReservationState.HELD, ReservationState.BOOKED)}
    after = changes([], uses)
    keys = set(before[ReservationState.HELD]) | set(before[ReservationState.BOOKED]) | set(after)
    stock = lock_days(ctx, keys)
    free = {key: stock[key].free + before[ReservationState.HELD].get(key, 0) + before[ReservationState.BOOKED].get(key, 0) for key in keys}
    missing = _missing(ctx, uses, free, event_date or order.event_date)
    if missing:
        return missing
    ordered = sorted(keys)
    added = {kind: [(after.get(key, 0) if state == kind else 0) - before[kind].get(key, 0) for key in ordered] for kind in before}
    ctx.db.execute(
        WRITE_DAYS,
        {
            "workspace": ctx.workspace_id,
            "items": [key[0] for key in ordered],
            "days": [key[1] for key in ordered],
            "held": added[ReservationState.HELD],
            "booked": added[ReservationState.BOOKED],
        },
    )
    for row in old:
        ctx.db.delete(row)
    ctx.db.flush()
    ctx.db.add_all(_row(ctx, order, use, state) for use in uses)
    ctx.db.flush()
    return []


def release(ctx: Context, order: Order) -> None:
    """Gives everything back at once. The rows stay as history."""
    kept = [_use(row) for row in reservations(ctx, order.id)]
    if kept:
        reserve(ctx, order, [], ReservationState.RELEASED)
        ctx.db.add_all(_row(ctx, order, use, ReservationState.RELEASED) for use in kept)
        ctx.db.flush()


def _row(ctx: Context, order: Order, use: Use, state: ReservationState) -> Reservation:
    return Reservation(
        workspace_id=ctx.workspace_id,
        order_id=order.id,
        item_id=use.item_id,
        quantity=use.quantity,
        first_day=use.first_day,
        last_day=use.last_day,
        state=state,
    )


def _use(row: Reservation) -> Use:
    return Use(row.item_id, row.quantity, row.first_day, row.last_day)


def note_refusals(ctx: Context, missing: Iterable[Shortage], event_date: date) -> None:
    """Remembers wishes that could not be met, as a hint what to buy next."""
    ctx.db.add_all(
        Refusal(workspace_id=ctx.workspace_id, item_id=s.item_id, wanted=s.wanted, free=s.free, event_date=event_date, created_at=ctx.now) for s in missing
    )
