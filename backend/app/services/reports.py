"""What the owner wants to know: money per month, open balances, how busy everything is, and what we had to refuse.

All money comes from the ledger. So the numbers of this page add up to what the orders and the customers show.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, case, cast, func, select

from app.core.clock import LOCAL, MONTHS, local_day
from app.domain.prices import ZERO
from app.models import EntryKind, LedgerEntry, Order, Refusal, StockDay
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.ledger import money_of_many
from app.services.order_view import OPEN_STATES, due_day

SATURDAY = 6  # as PostgreSQL and Python count the days of a week


def report(ctx: Context, months: int) -> dict[str, Any]:
    """The last months, this one included."""
    first = month_before(ctx.today, months - 1)
    return {"months": months, "money": list(by_month(ctx, first)), "open": balances(ctx), "busy": busy(ctx, first), "refused": refused(ctx, first)}


def month_before(day: date, count: int) -> date:
    """The first day of a month, counted back from this one."""
    months = day.year * 12 + day.month - 1 - count
    return date(months // 12, months % 12 + 1, 1)


# ---------------------------------------------------------------- money


def by_month(ctx: Context, first: date) -> Iterator[dict[str, Any]]:
    """What was charged and what came in, by the day of the entry. A cancelled order counts against the month in which it was cancelled.

    Months without any entry stand in the list too. Those before the first order of the company do not.
    """
    came_in = LedgerEntry.kind.in_([EntryKind.PAYMENT, EntryKind.REFUND])
    month = cast(func.date_trunc("month", func.timezone(LOCAL.key, LedgerEntry.created_at)), Date)
    totals = select(
        month,
        func.sum(case((came_in, 0), else_=LedgerEntry.amount)),
        func.sum(case((came_in, -LedgerEntry.amount), else_=0)),
        func.count().filter(LedgerEntry.kind == EntryKind.CHARGE),
    ).group_by(month)  # fmt: skip
    found = {day: (booked, paid, orders) for day, booked, paid, orders in ctx.db.execute(totals)}
    this_month = month_before(ctx.today, 0)
    start = max(first, min([*found, this_month]))
    while start <= this_month:
        booked, paid, orders = found.get(start, (ZERO, ZERO, 0))
        yield {
            "month": start.isoformat(),
            "name": f"{MONTHS[start.month - 1]} {start.year}",
            "booked": f"{booked:.2f}",
            "paid": f"{paid:.2f}",
            "orders": orders,
        }
        start = month_before(start, -1)


def balances(ctx: Context) -> dict[str, Any]:
    """What customers still owe today, by the month in which it is due."""
    orders = list(ctx.db.scalars(select(Order).where(Order.state.in_(OPEN_STATES))))
    money = money_of_many(ctx, [order.id for order in orders])
    due: dict[str, list[Decimal]] = defaultdict(list)
    too_much = [-money[order.id].balance for order in orders if order.id in money and money[order.id].balance < 0]
    for order in orders:
        balance = money[order.id].balance if order.id in money else ZERO
        if balance > 0:
            day = due_day(order, ctx.terms)
            due["overdue" if day < ctx.today else day.replace(day=1).isoformat()].append(balance)
    names = {key: "Overdue" if key == "overdue" else f"{MONTHS[date.fromisoformat(key).month - 1]} {key[:4]}" for key in due}
    return {
        "total": f"{sum(map(sum, due.values()), ZERO):.2f}", "orders": sum(map(len, due.values())),
        "parts": [
            {"key": key, "name": names[key], "amount": f"{sum(due[key], ZERO):.2f}", "orders": len(due[key])}
            for key in sorted(due, key=lambda key: (key != "overdue", key))
        ],
        "too_much": f"{sum(too_much, ZERO):.2f}", "too_much_orders": len(too_much),
    }  # fmt: skip


# ---------------------------------------------------------------- things


def busy(ctx: Context, first: date) -> dict[str, Any]:
    """How much of every item was out on an average Saturday, and on how many days nothing was left.

    A normal week would make everything look idle, because hardly anybody celebrates on a Tuesday.
    """
    first = max(first, ctx.db.scalar(select(func.min(StockDay.day)).where(StockDay.booked > 0)) or first)
    saturdays = sum(1 for day in _days(first, ctx.today) if day.isoweekday() == SATURDAY)
    is_saturday = func.extract("isodow", StockDay.day) == SATURDAY
    is_full = (StockDay.booked > 0) & (StockDay.booked + StockDay.held + StockDay.repair >= StockDay.owned + StockDay.partner)
    days = (
        select(StockDay.item_id, func.coalesce(func.sum(StockDay.booked).filter(is_saturday), 0), func.count().filter(is_full))
        .where(StockDay.day >= first, StockDay.day <= ctx.today).group_by(StockDay.item_id)
    )  # fmt: skip
    out = {item_id: (on_saturdays, full) for item_id, on_saturdays, full in ctx.db.execute(days)}
    catalog = load_catalog(ctx)
    rows = [
        {
            "code": item.code, "name": item.name, "group": catalog.group_of(item).code, "owned": item.owned,
            "percent": min(100, round(100 * out.get(item.id, (0, 0))[0] / (item.owned * saturdays))) if item.owned and saturdays else 0,
            "full_days": out.get(item.id, (0, 0))[1],
        }
        for item in catalog.items.values() if item.is_active
    ]  # fmt: skip
    return {
        "from": first.isoformat(), "saturdays": saturdays, "items": sorted(rows, key=lambda row: (-row["percent"], -row["full_days"], row["name"])),
        "groups": [[group.code, group.name] for group in catalog.groups.values()],
    }  # fmt: skip


def _days(first: date, last: date) -> Iterable[date]:
    return (first + timedelta(days=number) for number in range((last - first).days + 1))


@dataclass(slots=True)
class Wish:
    """Everything that was asked for one item in vain. Who tries the same day five times still needs one tent."""

    tries: int = 0
    short: dict[date, int] | None = None

    def add(self, day: date, missing: int) -> None:
        self.tries += 1
        self.short = {**(self.short or {}), day: max(missing, (self.short or {}).get(day, 0))}


def refused(ctx: Context, first: date) -> list[dict[str, Any]]:
    """Wishes that failed because something was not free, with what they would have brought and what more pieces would cost."""
    wishes: dict[int, Wish] = defaultdict(Wish)
    for row in ctx.db.scalars(select(Refusal)):
        if local_day(row.created_at) >= first:
            wishes[row.item_id].add(row.event_date, row.wanted - row.free)
    catalog, rows = load_catalog(ctx), []
    for item_id, wish in wishes.items():
        item, short = catalog.by_id[item_id], wish.short or {}
        most, lost = max(short.values()), sum(short.values()) * item.price
        rows.append({
            "code": item.code, "name": item.name, "tries": wish.tries, "days": len(short), "short": most,
            "lost": f"{lost:.2f}", "cost": f"{most * item.replace_price:.2f}",
        })  # fmt: skip
    return sorted(rows, key=lambda row: (-Decimal(row["lost"]), row["name"]))
