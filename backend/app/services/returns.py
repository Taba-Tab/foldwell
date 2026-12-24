"""After the pickup: counting, damage and the final invoice.

Nothing is charged before the office has approved it and the customer had the chance to answer.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.core.clock import local_day
from app.core.errors import AppError, not_found
from app.domain.orders import STATE_WORDS
from app.domain.prices import cents, dollars
from app.models import Damage, DamageState, EntryKind, Item, Order, OrderState, Photo, ReturnCount, StopKind, StoredFile
from app.services import letters
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.crew import add_photo
from app.services.emails import write
from app.services.ledger import add_entry, money_of
from app.services.orders import customer_of, lines_of, set_state
from app.services.payments import request_refund
from app.services.stock_changes import ASK, LATER, send_to_repair, set_owned
from app.services.stops import stops_of

BROKEN, GONE = "damaged", "missing"
# A first guess for a repair, as a part of the price of a new piece. The office corrects it.
REPAIR_PART = Decimal("0.25")
DAYS_TO_ANSWER = 3
WAITING = (DamageState.FOUND, DamageState.ASKED, DamageState.ANSWERED)


@dataclass(frozen=True, slots=True)
class Counted:
    item_id: int
    back: int
    damaged: int = 0
    note: str = ""


def sent_pieces(ctx: Context, order: Order) -> dict[int, int]:
    """What left the warehouse: the item lines of the agreed version."""
    return {line.item_id: line.quantity for line in lines_of(ctx, order) if line.kind == "item" and line.item_id}


def counts_of(ctx: Context, order_id: int) -> dict[int, ReturnCount]:
    return {row.item_id: row for row in ctx.db.scalars(select(ReturnCount).where(ReturnCount.order_id == order_id).order_by(ReturnCount.id))}


def damages_of(ctx: Context, order_id: int) -> list[Damage]:
    return list(ctx.db.scalars(select(Damage).where(Damage.order_id == order_id).order_by(Damage.id)))


def crew_counts(ctx: Context, order_id: int) -> dict[str, dict[str, int]]:
    """What the crew has typed at the pickup. The warehouse starts with these numbers."""
    stop = stops_of(ctx, order_id).get(StopKind.PICKUP)
    return {code: entry["value"] for code, entry in stop.checked.get("count", {}).items()} if stop else {}


def save_counts(ctx: Context, order: Order, rows: Iterable[Counted]) -> None:
    """Saves the count of the warehouse. A later count replaces the first one, as long as nothing was decided about the item.

    The caller has locked the order.
    """
    if order.state != OrderState.PICKED_UP:
        raise AppError(409, "wrong_step", f"This order is {STATE_WORDS[order.state].lower()}. Pieces are counted after the pickup.")
    sent, known, damages, items = sent_pieces(ctx, order), counts_of(ctx, order.id), damages_of(ctx, order.id), load_catalog(ctx).by_id
    decided = {damage.item_id for damage in damages if damage.state != DamageState.FOUND}
    for row in rows:
        if row.item_id not in sent:
            raise AppError(422, "not_sent", "This item was not part of the order.")
        item, number = items[row.item_id], sent[row.item_id]
        if not 0 <= row.back <= number or not 0 <= row.damaged <= row.back:
            raise AppError(422, "wrong_count", f"{item.name}: {number} were sent. Please check the numbers.", {str(item.id): f"At most {number}."})
        old = known.get(item.id)
        if old and (old.back, old.damaged, old.note) == (row.back, row.damaged, row.note):
            continue
        if item.id in decided:
            raise AppError(409, "decided", f"{item.name}: somebody has already decided about the damage. It cannot be counted again.")
        count = old or ReturnCount(workspace_id=ctx.workspace_id, order_id=order.id, item_id=item.id, sent=number, back=0, missing=number, counted_at=ctx.now)
        count.sent, count.back, count.missing, count.damaged, count.note = number, row.back, number - row.back, row.damaged, row.note
        count.member_id, count.counted_at = ctx.actor.member_id, ctx.now
        ctx.db.add(count)
        for damage in damages:
            if damage.item_id == item.id:
                ctx.db.delete(damage)
        _find_damage(ctx, order, item, count)
    ctx.db.flush()
    ctx.record("order", order.id, "pieces counted", "", _count_words(ctx, order))


def _find_damage(ctx: Context, order: Order, item: Item, count: ReturnCount) -> None:
    for kind, quantity in ((BROKEN, count.damaged), (GONE, count.missing)):
        if quantity:
            ctx.db.add(
                Damage(
                    workspace_id=ctx.workspace_id, order_id=order.id, item_id=item.id, kind=kind, quantity=quantity, text=count.note,
                    amount=suggested(order, item, kind, quantity), repair_days=3 if kind == BROKEN else 0, state=DamageState.FOUND,
                    member_id=ctx.actor.member_id, created_at=ctx.now,
                )
            )  # fmt: skip


def suggested(order: Order, item: Item, kind: str, quantity: int) -> Decimal:
    """A lost piece costs what a new one costs. The damage waiver covers repairs, and nothing else."""
    if kind == GONE:
        return item.replace_price * quantity
    return Decimal(0) if order.options.get("waiver") else cents(item.replace_price * quantity * REPAIR_PART)


def _count_words(ctx: Context, order: Order) -> str:
    rows = counts_of(ctx, order.id).values()
    damaged, missing = sum(row.damaged for row in rows), sum(row.missing for row in rows)
    return f"{sum(row.back for row in rows)} pieces are back, {damaged} damaged, {missing} missing"


# ---------------------------------------------------------------- deciding


def lock_damage(ctx: Context, order: Order, damage_id: int) -> Damage:
    damage = ctx.db.scalar(select(Damage).where(Damage.id == damage_id, Damage.order_id == order.id).with_for_update())
    if damage is None:
        raise not_found("damage")
    return damage


def answer_until(damage: Damage) -> Any:
    return local_day(damage.asked_at) + timedelta(days=DAYS_TO_ANSWER) if damage.asked_at else None


def ask_customer(ctx: Context, order: Order, damage: Damage, amount: Decimal, text: str, repair_days: int, decision: str = ASK) -> None:
    """Shows the damage to the customer, with photo and price. The pieces go to repair at once."""
    _must_be(damage, DamageState.FOUND)
    item = load_catalog(ctx).by_id[damage.item_id]
    if damage.kind == BROKEN and order.options.get("waiver"):
        raise AppError(409, "waiver", "The customer has booked the damage waiver. This repair is on us.")
    most = item.replace_price * damage.quantity
    if not 0 < amount <= most:
        limit = f"At most {dollars(most)}."
        raise AppError(422, "wrong_amount", f"{limit} That is the price of a new one.", {"amount": limit})
    _take_out_of_stock(ctx, order, damage, repair_days, decision)
    damage.amount, damage.text, damage.state, damage.asked_at = amount, text, DamageState.ASKED, ctx.now
    if damage.photo_id:
        # From now on the customer may see the photo.
        photo = ctx.db.get_one(Photo, (ctx.workspace_id, damage.photo_id))
        ctx.db.get_one(StoredFile, (ctx.workspace_id, photo.file_id)).audience = "customer"
    ctx.db.flush()
    ctx.record("order", order.id, "damage shown to the customer", "", f"{damage_words(ctx, damage)}, {dollars(amount)}")
    customer = customer_of(ctx, order)
    if customer:
        write(ctx, "damage", letters.damage(order, damage_words(ctx, damage), amount), customer.name, customer.email, order)


def answer_damage(ctx: Context, order: Order, damage: Damage, agrees: bool, note: str) -> None:
    """The customer agrees, or sees it differently. The office gets both answers."""
    if damage.state not in (DamageState.ASKED, DamageState.ANSWERED):
        raise AppError(409, "wrong_step", "This is already decided.")
    damage.state, damage.customer_agrees, damage.customer_note = DamageState.ANSWERED, agrees, note
    ctx.db.flush()
    ctx.record("order", order.id, "answer about the damage", damage_words(ctx, damage), "agrees" if agrees else f"does not agree. {note}".strip())


def charge_damage(ctx: Context, order: Order, damage: Damage, amount: Decimal | None = None) -> None:
    """Puts the approved amount on the final invoice. Only after an answer, or when the time to answer is over."""
    until = answer_until(damage)
    if damage.state == DamageState.ASKED and until and ctx.today <= until:
        raise AppError(409, "wait_for_answer", "The customer can still answer. You can charge it after the answer, or when the time is over.")
    _must_be(damage, DamageState.ASKED, DamageState.ANSWERED)
    if amount is not None:
        if not 0 < amount <= damage.amount:
            raise AppError(422, "wrong_amount", f"The customer has seen {dollars(damage.amount)}. It can only become less.", {"amount": "Only less."})
        damage.amount = amount
    damage.state = DamageState.CHARGED
    label = f"{'Repair' if damage.kind == BROKEN else 'Missing'}: {damage_words(ctx, damage)}"
    add_entry(ctx, order.id, EntryKind.FEE, damage.amount, label, f"damage:{damage.id}")
    ctx.db.flush()
    ctx.record("order", order.id, "damage charged", "", f"{label}, {dollars(damage.amount)}")


def drop_damage(ctx: Context, order: Order, damage: Damage, repair_days: int = 0, decision: str = ASK) -> None:
    """The company pays for it."""
    _must_be(damage, *WAITING)
    if damage.state == DamageState.FOUND:
        _take_out_of_stock(ctx, order, damage, repair_days, decision)
    damage.state = DamageState.DROPPED
    ctx.db.flush()
    ctx.record("order", order.id, "damage not charged", "", damage_words(ctx, damage))


def _must_be(damage: Damage, *states: DamageState) -> None:
    if damage.state not in states:
        raise AppError(409, "wrong_step", "Somebody has already decided about this. Please reload the page.")


def _take_out_of_stock(ctx: Context, order: Order, damage: Damage, repair_days: int, decision: str) -> None:
    """Broken pieces are missing while they are repaired. Lost pieces are not ours any more."""
    where = f"Order F-{order.number}"
    item = load_catalog(ctx).by_id[damage.item_id]
    if damage.kind == GONE:
        set_owned(ctx, item.id, item.owned - damage.quantity, f"Did not come back. {where}", decision)
    elif repair_days > 0:
        damage.repair_days = repair_days
        send_to_repair(ctx, item.id, damage.quantity, ctx.today, ctx.today + timedelta(days=repair_days - 1), where, decision)
    else:
        damage.repair_days = 0


def damage_words(ctx: Context, damage: Damage) -> str:
    name = load_catalog(ctx).by_id[damage.item_id].name
    what = f"{damage.quantity} × {name[0].lower()}{name[1:]}"
    return f"{what} {'did not come back' if damage.kind == GONE else 'damaged'}" + (f", {damage.text}" if damage.text else "")


def damage_photo(ctx: Context, order: Order, damage: Damage, key: UUID, data: bytes) -> Photo:
    photo = add_photo(ctx, key, order.id, None, "damage", data)
    damage.photo_id = photo.id
    if damage.state != DamageState.FOUND:
        ctx.db.get_one(StoredFile, (ctx.workspace_id, photo.file_id)).audience = "customer"
    ctx.db.flush()
    return photo


# ---------------------------------------------------------------- the end


def close_order(ctx: Context, order: Order) -> None:
    """Everything is counted and decided. The final invoice is ready, and too much money goes back."""
    if order.state != OrderState.PICKED_UP:
        raise AppError(409, "wrong_step", f"This order is {STATE_WORDS[order.state].lower()}. It cannot be closed.")
    not_counted = len(set(sent_pieces(ctx, order)) - set(counts_of(ctx, order.id)))
    if not_counted:
        raise AppError(409, "not_counted", f"{not_counted} {'item is' if not_counted == 1 else 'items are'} not counted yet.")
    if any(damage.state in WAITING for damage in damages_of(ctx, order.id)):
        raise AppError(409, "damage_open", "There is still a damage that nobody has decided about.")
    set_state(ctx, order, OrderState.CLOSED)
    order.closed_at = ctx.now
    money = money_of(ctx, order.id)
    if money.balance < 0:
        request_refund(ctx, order, -money.balance, "Paid too much")
    customer = customer_of(ctx, order)
    if customer:
        write(ctx, "thank_you", letters.thank_you(order, money), customer.name, customer.email, order)
    ctx.db.flush()


def count_everything_back(ctx: Context, order: Order) -> None:
    """The usual case: every piece is back and fine. One click instead of thirty numbers."""
    crew = crew_counts(ctx, order.id)
    codes = {item_id: item.code for item_id, item in load_catalog(ctx).by_id.items()}
    rows = []
    for item_id, number in sent_pieces(ctx, order).items():
        seen = crew.get(codes[item_id], {})
        rows.append(Counted(item_id, min(number, seen.get("back", number)), min(number, seen.get("damaged", 0))))
    save_counts(ctx, order, rows)


__all__ = [
    "BROKEN", "GONE", "LATER", "Counted", "answer_damage", "answer_until", "ask_customer", "charge_damage", "close_order", "count_everything_back", "counts_of",
    "crew_counts", "damage_photo", "damage_words", "damages_of", "drop_damage", "lock_damage", "save_counts", "sent_pieces", "suggested",
]  # fmt: skip
