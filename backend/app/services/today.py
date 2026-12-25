"""What needs a person now? The first screen of the office, with the most urgent things on top.

Nothing here is a stored task. Every line comes from the state of an order, a stop or a message, so it disappears by itself
as soon as the thing is done.
"""

from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import timedelta
from itertools import groupby
from typing import Any

from sqlalchemy import func, select

from app.core.clock import day_text, local_day
from app.domain.prices import ZERO, dollars
from app.models import (
    ChangeRequest,
    Contract,
    Damage,
    DamageState,
    Email,
    EmailState,
    Inquiry,
    InquiryState,
    OpenPoint,
    Order,
    OrderState,
    ReturnCount,
    Stop,
    StopKind,
    StopState,
    ThreadMessage,
)
from app.services.context import Context
from app.services.emails import last_written
from app.services.ledger import money_of_many
from app.services.order_view import OPEN_STATES, due_day, window_text
from app.services.returns import answer_until
from app.services.stock_changes import lacking, losing_orders
from app.services.trucks import board

TRUCK_DAYS = 7


@dataclass(frozen=True, slots=True)
class Task:
    """One line of the list, with one button that leads to the solution."""

    kind: str
    title: str
    text: str
    button: str
    link: str
    order_id: int | None = None


def today(ctx: Context) -> dict[str, Any]:
    now = (_lost_payments, _short_items, _crew_points, _without_truck, _unsent, _unsigned, _overdue, _inquiries)
    soon = (_changes, _damages, _messages, _to_count)
    return {
        "today": ctx.today.isoformat(),
        "now": [asdict(task) for find in now for task in find(ctx)],
        "soon": [asdict(task) for find in soon for task in find(ctx)],
        "board": board(ctx, ctx.today, 1),
    }


def _about(order: Order) -> str:
    return f"F-{order.number}, {order.title}, {day_text(order.event_date)}"


def _order_link(order: Order, part: str = "") -> str:
    return f"/office/orders/{order.id}{'#' + part if part else ''}"


# ---------------------------------------------------------------- now


def _lost_payments(ctx: Context) -> Iterator[Task]:
    """Money arrived, but the order could not follow."""
    orders = list(ctx.db.scalars(select(Order).where(Order.needs_person != "").order_by(Order.event_date, Order.id)))
    money = money_of_many(ctx, [order.id for order in orders])
    for order in orders:
        paid = dollars(money[order.id].paid_now) if order.id in money else "Money"
        title, text, button = {
            "paid_too_late": (f"{paid} paid, but nothing is booked", "The payment came after the hold, and something is taken now.", "Find a way"),
            "paid_after_cancel": (f"{paid} paid for a cancelled order", "The money has to go back.", "Send it back"),
            "paid_too_little": (f"Only {paid} paid", "The payment is lower than the amount that we have asked for.", "Look at it"),
            "refund_failed": ("A refund did not arrive", "The payment provider has sent it back to us.", "Try it again"),
        }.get(order.needs_person, ("This order needs a person", order.needs_person, "Look at it"))
        yield Task("payment", title, f"{_about(order)}. {text}", button, _order_link(order), order.id)


def _short_items(ctx: Context) -> Iterator[Task]:
    """Somebody has decided "later" when an item became fewer. Now it is later."""
    for _, group in groupby(sorted(lacking(ctx), key=lambda lack: (lack.item_id, lack.day)), key=lambda lack: lack.item_id):
        lacks = list(group)
        first, most = lacks[0], max(lack.missing for lack in lacks)
        orders = losing_orders(ctx, first.item_id, [lack.day for lack in lacks])
        days = day_text(first.day) if len(lacks) == 1 else f"{day_text(first.day)} to {day_text(lacks[-1].day)}"
        text = f"{days}. {len(orders)} {'order needs' if len(orders) == 1 else 'orders need'} more than we have."
        yield Task("stock", f"{first.name}: {most} missing", text, "See who needs it", f"/office/stock?item={first.code}&day={first.day.isoformat()}")


def _unsent(ctx: Context) -> Iterator[Task]:
    """The mail server has refused an email five times, so the customer does not know what they should."""
    if count := ctx.db.scalar(select(func.count()).select_from(Email).where(Email.state == EmailState.FAILED)):
        title = "An email could not be sent" if count == 1 else f"{count} emails could not be sent"
        yield Task("email", title, "Check the address, or call.", "See which one" if count == 1 else "See them", "/office/outbox?state=failed")


POINT_TITLES = {
    "nobody": "Nobody was there",
    "changed_meanwhile": "Finished work does not fit the new plan",
    "missing": "The crew is missing something",
    "broken": "Something is broken",
    "place": "The place is not as planned",
    "late": "A truck is late",
}


def _crew_points(ctx: Context) -> Iterator[Task]:
    rows = select(OpenPoint, Order).outerjoin(Order, Order.id == OpenPoint.order_id).where(OpenPoint.solved_at.is_(None)).order_by(OpenPoint.id)
    for point, order in ctx.db.execute(rows):
        title = POINT_TITLES.get(point.kind, "The crew has a problem")
        text = f"{point.text} ({_about(order)})" if order else point.text
        yield Task("crew", title, text, "Solve it", _order_link(order, "points") if order else "/office/trucks", order.id if order else None)


def _without_truck(ctx: Context) -> Iterator[Task]:
    rows = (
        select(Stop, Order)
        .join(Order, Order.id == Stop.order_id)
        .where(Stop.trip_id.is_(None), Stop.state == StopState.PLANNED, Stop.day.between(ctx.today, ctx.today + timedelta(days=TRUCK_DAYS)))
        .order_by(Stop.day, Stop.window_start, Stop.id)
    )
    for stop, order in ctx.db.execute(rows):
        what = "Delivery" if stop.kind == StopKind.DELIVERY else "Pickup"
        yield Task(
            "truck", f"{what} on {day_text(stop.day)} has no truck", f"{_about(order)}. Agreed: {window_text(stop)}.", "Put it on a truck",
            f"/office/trucks?day={stop.day.isoformat()}&stop={stop.id}", order.id,
        )  # fmt: skip


def _unsigned(ctx: Context) -> Iterator[Task]:
    """The plan has changed since the last signature."""
    signed = select(Contract.id).where(Contract.order_id == Order.id, Contract.version == Order.version)
    for order in ctx.db.scalars(select(Order).where(Order.state == OrderState.BOOKED, ~signed.exists()).order_by(Order.delivery_day, Order.id)):
        title, link = f"Version {order.version} is not signed", _order_link(order, "documents")
        yield Task("contract", title, f"{_about(order)}.", "Ask for the signature", link, order.id)


def _overdue(ctx: Context) -> Iterator[Task]:
    last_day = ctx.today + timedelta(days=ctx.terms.booking.balance_due_days)
    orders = list(ctx.db.scalars(select(Order).where(Order.state.in_(OPEN_STATES), Order.delivery_day < last_day).order_by(Order.delivery_day, Order.id)))
    money, reminded = money_of_many(ctx, [order.id for order in orders]), last_written(ctx, "reminder", [order.id for order in orders])
    for order in orders:
        balance = money[order.id].balance if order.id in money else ZERO
        if balance > 0:
            since = f"Due since {day_text(due_day(order, ctx.terms))}"
            button = "Call them" if order.id in reminded else "Remind the customer"
            since += f", reminded on {day_text(local_day(reminded[order.id]))}." if order.id in reminded else ", nobody has reminded them yet."
            yield Task("money", f"{dollars(balance)} are overdue", f"{_about(order)}. {since}", button, _order_link(order, "money"), order.id)


def _inquiries(ctx: Context) -> Iterator[Task]:
    for inquiry in ctx.db.scalars(select(Inquiry).where(Inquiry.state == InquiryState.NEW).order_by(Inquiry.received_at, Inquiry.id)):
        words = inquiry.subject or " ".join(inquiry.body.split()[:8])
        text = f"From {inquiry.name or 'somebody without a name'}, {day_text(local_day(inquiry.received_at))}."
        yield Task("inquiry", words, text, "Answer", f"/office/inbox/{inquiry.id}")


# ---------------------------------------------------------------- also waiting, but not on fire


def _changes(ctx: Context) -> Iterator[Task]:
    rows = select(ChangeRequest, Order).join(Order, Order.id == ChangeRequest.order_id).where(ChangeRequest.state == "open").order_by(ChangeRequest.id)
    for wish, order in ctx.db.execute(rows):
        more = wish.new_total - wish.old_total
        money = "The price stays." if more == 0 else f"{dollars(abs(more))} {'more' if more > 0 else 'less'}."
        yield Task("change", "A customer wants to change the plan", f"{_about(order)}. {money}", "Decide", _order_link(order, "change"), order.id)


def _damages(ctx: Context) -> Iterator[Task]:
    """Answered by the customer, or silent for longer than the time to answer."""
    rows = select(Damage, Order).join(Order, Order.id == Damage.order_id).where(Damage.state.in_([DamageState.ASKED, DamageState.ANSWERED])).order_by(Damage.id)
    for damage, order in ctx.db.execute(rows):
        until = answer_until(damage)
        if damage.state == DamageState.ANSWERED:
            title = "The customer agrees with a charge" if damage.customer_agrees else "The customer sees a damage differently"
        elif until and until < ctx.today:
            title = "No answer about a damage"
        else:
            continue
        yield Task("damage", title, f"{_about(order)}. {damage.text}, {dollars(damage.amount)}.", "Decide", _order_link(order, "returns"), order.id)


def _messages(ctx: Context) -> Iterator[Task]:
    unread = (
        select(ThreadMessage.order_id, func.count().label("count"), func.max(ThreadMessage.id).label("last"))
        .where(ThreadMessage.author == "customer", ThreadMessage.seen_at.is_(None))
        .group_by(ThreadMessage.order_id)
        .subquery()
    )
    rows = (
        select(Order, unread.c.count, ThreadMessage.text)
        .join(unread, unread.c.order_id == Order.id)
        .join(ThreadMessage, ThreadMessage.id == unread.c.last)
        .order_by(unread.c.last)
    )
    for order, count, text in ctx.db.execute(rows):
        title = "A message from a customer" if count == 1 else f"{count} messages from a customer"
        yield Task("message", title, f"{_about(order)}. “{short(text)}”", "Read and answer", _order_link(order, "messages"), order.id)


def _to_count(ctx: Context) -> Iterator[Task]:
    counted = select(ReturnCount.id).where(ReturnCount.order_id == Order.id)
    rows = select(Order, counted.exists()).where(Order.state == OrderState.PICKED_UP).order_by(Order.pickup_day, Order.id)
    for order, is_counted in ctx.db.execute(rows):
        title, button = ("Counted, but not closed", "Close the order") if is_counted else ("Back in the warehouse, not counted", "Count it")
        yield Task("returns", title, f"{_about(order)}.", button, _order_link(order, "returns"), order.id)


def short(text: str, most: int = 90) -> str:
    words = " ".join(text.split())
    return words if len(words) <= most else words[: most - 1].rsplit(" ", 1)[0] + "…"
