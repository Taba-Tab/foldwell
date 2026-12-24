"""An order in the words of the people who look at it: plan, money, documents, and what comes next.

Portal and office use the same functions. In the portal they run with the database role of the portal, which sees nothing
but the rows of one customer. So nothing here may read a table that this role cannot see.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.core.clock import clock_text, day_text, local_day
from app.domain.crew import step_words
from app.domain.orders import STATE_WORDS, balance_due_on
from app.domain.prices import dollars
from app.models import (
    ChangeRequest,
    Contract,
    Damage,
    DamageState,
    EntryKind,
    LedgerEntry,
    Order,
    OrderState,
    Photo,
    ReturnCount,
    Stop,
    StopKind,
    StopState,
    ThreadMessage,
)  # fmt: skip
from app.services.company_settings import Terms
from app.services.context import Context
from app.services.contracts import contract_out, contracts_of
from app.services.ledger import Money, entries, money_of
from app.services.orders import document_of, lines_of, version_of
from app.services.plans import plan_words
from app.services.returns import answer_until, counts_of, damages_of
from app.services.stops import stops_of

OPEN_STATES = (OrderState.BOOKED, OrderState.DELIVERED, OrderState.PICKED_UP, OrderState.CLOSED)


def order_facts(order: Order) -> dict[str, Any]:
    return {
        "id": order.id, "number": order.number, "code": order.code, "state": order.state, "state_words": STATE_WORDS[order.state], "title": order.title,
        "kind": order.event_kind, "guests": order.guests, "event_date": order.event_date.isoformat(), "delivery_day": order.delivery_day.isoformat(),
        "pickup_day": order.pickup_day.isoformat(), "version": order.version, "revision": order.revision, "needs_person": order.needs_person,
    }  # fmt: skip


def plan_facts(ctx: Context, order: Order, number: int | None = None) -> dict[str, Any]:
    """The agreed drawing with its price. Both come from the stored version and never from the price list of today."""
    version = version_of(ctx, order, number)
    document = document_of(version)
    price = {name: value for name, value in version.price.items() if name not in ("rules", "items", "zone_price")}
    return plan_words(document) | {"document": version.document, "price": price, "total": str(version.total)}


def version_total(ctx: Context, order: Order) -> Decimal:
    return version_of(ctx, order).total


# ---------------------------------------------------------------- money


def due_day(order: Order, terms: Terms) -> date:
    return balance_due_on(order.delivery_day, terms.booking.balance_due_days)


def is_overdue(order: Order, money: Money, terms: Terms, today: date) -> bool:
    return order.state in OPEN_STATES and money.balance > 0 and due_day(order, terms) < today


def money_facts(ctx: Context, order: Order) -> dict[str, Any]:
    money = money_of(ctx, order.id)
    return {
        "charged": str(money.charged), "paid": str(money.paid), "refunded": str(money.refunded), "balance": str(money.balance),
        "due_on": due_day(order, ctx.terms).isoformat(), "is_overdue": is_overdue(order, money, ctx.terms, ctx.today),
        "words": money_words(ctx, order, money), "entries": [entry_facts(entry) for entry in entries(ctx, order.id)],
    }  # fmt: skip


def entry_facts(entry: LedgerEntry) -> dict[str, Any]:
    return {
        "id": entry.id, "kind": entry.kind, "label": entry.label, "amount": str(entry.amount), "at": entry.created_at.isoformat(),
        "has_receipt": entry.kind in (EntryKind.PAYMENT, EntryKind.REFUND), "corrects": entry.corrects_id, "reference": entry.provider_ref or "",
    }  # fmt: skip


def money_words(ctx: Context, order: Order, money: Money) -> str:
    """One plain sentence: what was paid, what is open, until when."""
    if order.state not in OPEN_STATES:
        return f"You have paid {dollars(money.paid_now)}." if money.paid_now else "Nothing is paid yet."
    if money.balance > 0:
        when = day_text(due_day(order, ctx.terms), year=True)
        return f"You have paid {dollars(money.paid_now)}. {dollars(money.balance)} are open, due on {when}."
    if money.balance < 0:
        return f"You have paid {dollars(money.paid_now)}. {dollars(-money.balance)} are on the way back to you."
    return f"Everything is paid: {dollars(money.paid_now)}."


# ---------------------------------------------------------------- delivery and pickup


def stop_facts_of(stop: Stop | None) -> dict[str, Any] | None:
    if stop is None or stop.state == StopState.CANCELLED:
        return None
    is_pickup = stop.kind == StopKind.PICKUP
    return {
        "id": stop.id, "kind": stop.kind, "day": stop.day.isoformat(), "window": [stop.window_start, stop.window_end], "state": stop.state,
        "words": step_words(stop.state, is_pickup), "signed_by": stop.signed_by, "done_at": stop.done_at.isoformat() if stop.done_at else None,
    }  # fmt: skip


def window_text(stop: Stop) -> str:
    return f"{day_text(stop.day)}, {clock_text(stop.window_start)} to {clock_text(stop.window_end)}"


# ---------------------------------------------------------------- after the event


def return_facts(ctx: Context, order: Order) -> dict[str, Any]:
    names = {line.item_id: line.name for line in lines_of(ctx, order) if line.item_id}
    counts = counts_of(ctx, order.id).values()
    return {
        "counts": [count_facts(count, names) for count in counts],
        "all_back": bool(counts) and all(not count.damaged and not count.missing for count in counts),
        "damages": [damage_facts(ctx, damage, names) for damage in damages_of(ctx, order.id)],
    }


def count_facts(count: ReturnCount, names: Mapping[int, str]) -> dict[str, Any]:
    return {
        "item_id": count.item_id, "name": names.get(count.item_id, ""), "sent": count.sent, "back": count.back, "damaged": count.damaged,
        "missing": count.missing, "note": count.note,
    }  # fmt: skip


def damage_facts(ctx: Context, damage: Damage, names: Mapping[int, str]) -> dict[str, Any]:
    photo, until = ctx.db.get(Photo, (ctx.workspace_id, damage.photo_id)) if damage.photo_id else None, answer_until(damage)
    return {
        "id": damage.id, "item_id": damage.item_id, "name": names.get(damage.item_id, ""), "kind": damage.kind, "quantity": damage.quantity,
        "text": damage.text, "amount": str(damage.amount), "state": damage.state, "repair_days": damage.repair_days, "photo": photo.file_id if photo else None,
        "note": damage.customer_note, "agrees": damage.customer_agrees, "until": until.isoformat() if until else None,
    }  # fmt: skip


# ---------------------------------------------------------------- the conversation, photos and changes


def messages_of(ctx: Context, order_id: int) -> list[dict[str, Any]]:
    rows = ctx.db.scalars(select(ThreadMessage).where(ThreadMessage.order_id == order_id).order_by(ThreadMessage.id))
    return [{"id": row.id, "author": row.author, "text": row.text, "at": row.created_at.isoformat(), "seen": row.seen_at is not None} for row in rows]


def photos_of(ctx: Context, order_id: int, purposes: Iterable[str] = ()) -> list[dict[str, Any]]:
    found = select(Photo).where(Photo.order_id == order_id).order_by(Photo.id)
    if purposes:
        found = found.where(Photo.purpose.in_(purposes))
    return [{"id": row.file_id, "purpose": row.purpose, "caption": row.caption, "at": row.created_at.isoformat()} for row in ctx.db.scalars(found)]


def change_facts(ctx: Context, order_id: int) -> list[dict[str, Any]]:
    rows = ctx.db.scalars(select(ChangeRequest).where(ChangeRequest.order_id == order_id).order_by(ChangeRequest.id.desc()))
    return [
        {
            "id": row.id, "state": row.state, "note": row.note, "answer": row.answer, "document": row.document, "old_total": str(row.old_total),
            "new_total": str(row.new_total), "at": row.created_at.isoformat(), "answered_at": row.answered_at.isoformat() if row.answered_at else None,
        }
        for row in rows
    ]  # fmt: skip


# ---------------------------------------------------------------- what is done, and the one next thing


@dataclass(frozen=True, slots=True)
class Situation:
    order: Order
    money: Money
    stops: Mapping[StopKind, Stop]
    contracts: list[Contract]
    damages: list[Damage]
    today: date
    due_on: date

    @property
    def is_signed(self) -> bool:
        return any(contract.version == self.order.version for contract in self.contracts)


def situation_of(ctx: Context, order: Order) -> Situation:
    return Situation(
        order, money_of(ctx, order.id), stops_of(ctx, order.id), contracts_of(ctx, order.id), damages_of(ctx, order.id), ctx.today, due_day(order, ctx.terms)
    )


def next_step(now: Situation) -> dict[str, Any]:
    """The one next thing for the customer. `action` tells the page what the button does."""
    order, money, today = now.order, now.money, now.today

    def step(text: str, button: str = "", action: str = "", urgent: bool = False) -> dict[str, Any]:
        return {"text": text, "button": button, "action": action, "is_urgent": urgent}

    if order.needs_person == "paid_too_late":
        return step("Your payment came after the time we could hold your plan, and something is taken now. We will call you today.", "Get my money back",
                    "cancel", True)  # fmt: skip
    if order.state == OrderState.QUOTE:
        return step("Your plan is ready. Nothing is held until you book it.", "Look at my plan", "quote")
    if order.state == OrderState.HELD:
        return step("Everything is held for you. Finish the booking to keep it.", "Finish my booking", "booking", True)
    if order.state == OrderState.EXPIRED:
        return step("The time to pay is over, and the pieces are free again. Your plan is still here.", "Book it again", "plan")
    if order.state == OrderState.CANCELLED:
        back = f"{dollars(money.refunded)} went back to you." if money.refunded else "Nothing had to be paid back."
        return step(f"This event is cancelled. {back}")
    if order.state == OrderState.BOOKED and not now.is_signed:
        return step("Your plan has changed. Please read and sign the new version.", "Read and sign", "sign", True)
    if any(damage.state == DamageState.ASKED for damage in now.damages):
        return step("Something came back damaged. Please look at the photo and tell us what you think.", "Look at it", "damage", True)
    if money.balance > 0 and (order.state == OrderState.CLOSED or now.due_on < today):
        return step(f"{dollars(money.balance)} are open since {day_text(now.due_on)}.", "Pay now", "pay", True)
    if money.balance > 0:
        return step(f"The rest of {dollars(money.balance)} is due on {day_text(now.due_on, year=True)}.", "Pay the rest", "pay")
    return step(_quiet_words(now))


def _quiet_words(now: Situation) -> str:
    """Nothing to do for the customer. What happens next?"""
    order, delivery, pickup = now.order, now.stops.get(StopKind.DELIVERY), now.stops.get(StopKind.PICKUP)
    if order.state == OrderState.BOOKED and delivery:
        if delivery.state in (StopState.ON_THE_WAY, StopState.ARRIVED, StopState.WORK_DONE):
            return f"{step_words(delivery.state, False)}. We are at work for you."
        return f"Nothing to do. We deliver on {window_text(delivery)}."
    if order.state == OrderState.DELIVERED and pickup:
        return f"Everything stands. We pick it up on {window_text(pickup)}."
    if order.state == OrderState.PICKED_UP:
        return "Everything is on its way to the warehouse. We count it, and then you get the final invoice."
    return "Everything is done, and your final invoice is ready. Thank you."


def steps_of(now: Situation) -> list[dict[str, Any]]:
    """The way of the order from the plan to the final invoice, each step with its day."""
    order, money, stops = now.order, now.money, now.stops
    delivery, pickup = stops.get(StopKind.DELIVERY), stops.get(StopKind.PICKUP)
    is_booked = order.state in OPEN_STATES
    after_delivery = order.state in (OrderState.DELIVERED, OrderState.PICKED_UP, OrderState.CLOSED)
    signed = next((contract for contract in now.contracts if contract.version == order.version), None)
    rows = [
        ("Plan drawn", True, local_day(order.created_at), ""),
        ("Contract signed", signed is not None, local_day(signed.signed_at) if signed else None, signed.signer if signed else ""),
        ("Date booked", is_booked, local_day(order.booked_at) if order.booked_at else None, ""),
        ("Everything paid", is_booked and money.balance <= 0, None if money.balance <= 0 else now.due_on, "" if money.balance <= 0 else dollars(money.balance)),
        ("Set up", after_delivery, delivery.day if delivery else order.delivery_day, step_words(delivery.state, False) if delivery else ""),
        ("Your event", after_delivery and order.event_date < now.today, order.event_date, f"{order.guests} guests"),
        ("Picked up", order.state in (OrderState.PICKED_UP, OrderState.CLOSED), pickup.day if pickup else order.pickup_day, ""),
        ("Final invoice", order.state == OrderState.CLOSED, local_day(order.closed_at) if order.closed_at else None, ""),
    ]
    return [{"name": name, "done": done, "day": day.isoformat() if day else None, "note": note} for name, done, day, note in rows]


def document_facts(now: Situation) -> list[dict[str, Any]]:
    """Which PDFs exist for this order. The contract is a stored file, the others are printed from order and ledger when somebody opens them."""
    order, found = now.order, []
    if order.state == OrderState.QUOTE or order.quote_ends_on:
        found.append({"name": "Quote", "file": "quote.pdf", "note": ""})
    for contract in now.contracts:
        note = f"Signed on {day_text(local_day(contract.signed_at), year=True)}"
        found.append({"name": f"Contract, version {contract.version}", "file": f"contract-{contract.version}.pdf", "note": note})
    if order.state in OPEN_STATES:
        found.append({"name": "Final invoice" if order.state == OrderState.CLOSED else "Invoice", "file": "invoice.pdf", "note": ""})
    return found


__all__ = [
    "Situation", "change_facts", "contract_out", "document_facts", "due_day", "is_overdue", "messages_of", "money_facts", "money_words", "next_step",
    "order_facts", "photos_of", "plan_facts", "return_facts", "situation_of", "steps_of", "stop_facts_of", "window_text",
]  # fmt: skip
