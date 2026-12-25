"""When the number of usable pieces changes: bought, sold, sent to repair or rented from a partner.

Orders keep what they have. If a change would take something away from them, the app lists these orders first and asks for
a decision: rent the missing pieces from a partner, or keep the change and put it on the list of today.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on

from app.core.clock import day_text
from app.core.errors import AppError, not_found
from app.models import Item, Order, Reservation, ReservationState, StockChange, StockChangeKind, StockDay
from app.services.context import Context

ASK, PARTNER, LATER = "", "partner", "later"


@dataclass(frozen=True, slots=True)
class Lack:
    """A day on which orders and repairs need more than there is."""

    item_id: int
    code: str
    name: str
    day: date
    missing: int


def _lock_item(ctx: Context, item_id: int) -> Item:
    """No booking can read the number of pieces while it changes."""
    item = ctx.db.scalar(select(Item).where(Item.id == item_id).with_for_update().execution_options(populate_existing=True))
    if item is None:
        raise not_found("item")
    return item


def set_owned(ctx: Context, item_id: int, owned: int, reason: str, decision: str = ASK) -> list[Lack]:
    item = _lock_item(ctx, item_id)
    if owned == item.owned:
        return []
    change = StockChange(
        workspace_id=ctx.workspace_id, item_id=item_id, kind=StockChangeKind.OWNED, quantity=owned - item.owned, reason=reason, member_id=ctx.actor.member_id
    )
    ctx.db.add(change)
    ctx.record("item", item_id, "owned", item.owned, f"{owned}. {reason}".strip())
    item.owned = owned
    return _apply(ctx, item, decision)


def send_to_repair(ctx: Context, item_id: int, quantity: int, first: date, last: date, reason: str, decision: str = ASK) -> list[Lack]:
    item = _lock_item(ctx, item_id)
    if quantity > item.owned:
        raise AppError(422, "too_many", f"We own {item.owned} of these.", {"quantity": f"At most {item.owned}."})
    _add(ctx, item, StockChangeKind.REPAIR, quantity, first, last, reason)
    return _apply(ctx, item, decision)


def add_partner_pieces(ctx: Context, item_id: int, quantity: int, first: date, last: date, reason: str) -> None:
    item = _lock_item(ctx, item_id)
    _add(ctx, item, StockChangeKind.PARTNER, quantity, first, last, reason)
    _apply(ctx, item, LATER)


def end_change(ctx: Context, change_id: int, decision: str = ASK) -> list[Lack]:
    """A repair is finished earlier, or pieces of a partner go back earlier."""
    change = ctx.db.get(StockChange, (ctx.workspace_id, change_id))
    if change is None or change.kind == StockChangeKind.OWNED or change.ended_at:
        raise not_found("change")
    item = _lock_item(ctx, change.item_id)
    change.ended_at = ctx.now
    ctx.record("item", item.id, "ended", f"{change.kind}, {change.quantity} pieces", "")
    return _apply(ctx, item, decision)


def _add(ctx: Context, item: Item, kind: StockChangeKind, quantity: int, first: date, last: date, reason: str) -> None:
    if quantity < 1 or last < first:
        raise AppError(422, "wrong_days", "The number has to be at least 1, and the last day cannot come before the first.")
    row = StockChange(
        workspace_id=ctx.workspace_id, item_id=item.id, kind=kind, quantity=quantity, first_day=first, last_day=last, reason=reason,
        member_id=ctx.actor.member_id,
    )  # fmt: skip
    ctx.db.add(row)
    ctx.record("item", item.id, str(kind), "", f"{quantity} from {day_text(first)} to {day_text(last)}. {reason}".strip())


def _apply(ctx: Context, item: Item, decision: str) -> list[Lack]:
    """Brings the rows of all coming days up to date and handles what orders would lose."""
    ctx.db.flush()
    lacks = refresh_days(ctx, item)
    if not lacks or decision == LATER:
        return lacks
    if decision == PARTNER:
        for first, last, missing in _ranges(lacks):
            _add(ctx, item, StockChangeKind.PARTNER, missing, first, last, "Rented from a partner, so that no order loses anything")
        ctx.db.flush()
        return refresh_days(ctx, item)
    orders = losing_orders(ctx, item.id, [lack.day for lack in lacks])
    most = max(lack.missing for lack in lacks)
    message = f"{len(orders)} {'order' if len(orders) == 1 else 'orders'} would lose something. On the worst day {most} pieces are missing."
    raise AppError(409, "orders_would_lose", message, orders=orders, days=[{"day": lack.day.isoformat(), "missing": lack.missing} for lack in lacks])


def _ranges(lacks: list[Lack]) -> list[tuple[date, date, int]]:
    """Days in a row become one rental from the partner."""
    result = []
    for _, group in groupby(enumerate(lacks), key=lambda pair: pair[1].day - timedelta(days=pair[0])):
        days = [lack for _, lack in group]
        result.append((days[0].day, days[-1].day, max(lack.missing for lack in days)))
    return result


def refresh_days(ctx: Context, item: Item) -> list[Lack]:
    """Works out owned, repair and partner again for every day that has a row. The caller has locked the item.

    The database never stores more than there is. So on a day with too many orders the row keeps what these orders need,
    and the difference is returned as a lack. `lacking` finds the same difference at any time.
    """
    rows = ctx.db.scalars(
        select(StockDay).where(StockDay.item_id == item.id, StockDay.day >= ctx.today).order_by(StockDay.day).with_for_update()
        .execution_options(populate_existing=True)
    ).all()  # fmt: skip
    changes = _day_changes(ctx, item.id)
    lacks = []
    for row in rows:
        repair, partner = (sum(change.quantity for change in changes if change.kind == kind and change.first_day <= row.day <= change.last_day)
                           for kind in (StockChangeKind.REPAIR, StockChangeKind.PARTNER))  # fmt: skip
        missing = max(0, row.held + row.booked + repair - item.owned - partner)
        less_repair = min(repair, missing)
        row.owned, row.repair, row.partner = item.owned + missing - less_repair, repair - less_repair, partner
        if missing:
            lacks.append(Lack(item.id, item.code, item.name, row.day, missing))
    ctx.db.flush()
    return lacks


def _day_changes(ctx: Context, item_id: int) -> list[Any]:
    found = select(StockChange).where(StockChange.item_id == item_id, StockChange.ended_at.is_(None), StockChange.kind != StockChangeKind.OWNED)
    return list(ctx.db.scalars(found))


def lacking(ctx: Context) -> list[Lack]:
    """All coming days on which orders and repairs need more than there is. Compares the rows with the true numbers."""

    def total(kind: StockChangeKind) -> Any:
        return (
            select(func.coalesce(func.sum(StockChange.quantity), 0))
            .where(
                StockChange.item_id == StockDay.item_id, StockChange.kind == kind, StockChange.ended_at.is_(None), StockChange.first_day <= StockDay.day,
                StockChange.last_day >= StockDay.day,
            ).correlate(StockDay).scalar_subquery()
        )  # fmt: skip

    missing = StockDay.held + StockDay.booked + total(StockChangeKind.REPAIR) - Item.owned - total(StockChangeKind.PARTNER)
    rows = select(Item.id, Item.code, Item.name, StockDay.day, missing).join(Item, Item.id == StockDay.item_id).where(StockDay.day >= ctx.today, missing > 0)
    return [Lack(*row) for row in ctx.db.execute(rows.order_by(StockDay.day, Item.id))]


def most_needed(ctx: Context) -> dict[int, tuple[int, date]]:
    """For each item the largest number that orders and repairs need on one of the coming days, and this day."""
    need = StockDay.held + StockDay.booked + StockDay.repair - StockDay.partner
    rows = select(StockDay.item_id, need, StockDay.day).where(StockDay.day >= ctx.today).ext(distinct_on(StockDay.item_id))
    return {item_id: (count, day) for item_id, count, day in ctx.db.execute(rows.order_by(StockDay.item_id, need.desc(), StockDay.day))}


def losing_orders(ctx: Context, item_id: int, days: Iterable[date]) -> list[dict[str, Any]]:
    """Every order that uses the item on one of these days."""
    rows = (
        select(Order.id, Order.number, Order.title, Order.event_date, Order.state, func.sum(Reservation.quantity).label("pieces"))
        .join(Reservation, Reservation.order_id == Order.id)
        .where(Reservation.item_id == item_id, Reservation.state != ReservationState.RELEASED)
        .where(or_(*((Reservation.first_day <= day) & (Reservation.last_day >= day) for day in sorted(set(days)))))
        .group_by(Order.id, Order.number, Order.title, Order.event_date, Order.state)
        .order_by(Order.event_date, Order.number)
    )
    return [
        {"id": row.id, "number": row.number, "title": row.title, "event_date": row.event_date.isoformat(), "state": row.state, "pieces": int(row.pieces)}
        for row in ctx.db.execute(rows)
    ]
