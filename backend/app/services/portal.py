"""What a customer sees and does. Reading runs with the database role of the portal, which knows one customer only."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.core.errors import AppError, not_found
from app.domain.orders import STATE_WORDS
from app.domain.prices import dollars
from app.models import ChangeRequest, Contract, LedgerEntry, Order, OrderState, StopKind, StoredFile, ThreadMessage
from app.schemas.plans import PlanDocument
from app.services import order_view as view
from app.services.booking import cancel_terms
from app.services.context import Context
from app.services.documents import invoice_pdf, quote_pdf, receipt_pdf
from app.services.files import content
from app.services.orders import difference
from app.services.plans import look_at
from app.services.pricing import price_out
from app.services.stock import uses_of

LAST_FIRST = {OrderState.CANCELLED: 2, OrderState.EXPIRED: 2, OrderState.CLOSED: 1}


def own_order(ctx: Context, order_id: int) -> Order:
    """The first wall asks for the customer. The second wall, in the database, would refuse the row anyway."""
    order = ctx.db.scalar(select(Order).where(Order.id == order_id, Order.customer_id == ctx.actor.customer_id))
    if order is None:
        raise not_found("event")
    return order


def events(ctx: Context) -> list[dict[str, Any]]:
    orders = ctx.db.scalars(select(Order).where(Order.customer_id == ctx.actor.customer_id).order_by(Order.event_date, Order.id)).all()
    ordered = sorted(orders, key=lambda order: LAST_FIRST.get(order.state, 0))
    return [view.order_facts(order) | {"next": view.next_step(view.situation_of(ctx, order)), "plan": view.plan_facts(ctx, order)} for order in ordered]


def event(ctx: Context, order_id: int) -> dict[str, Any]:
    order = own_order(ctx, order_id)
    now = view.situation_of(ctx, order)
    refund = cancel_terms(ctx, order) if order.state in (OrderState.BOOKED, OrderState.EXPIRED) else None
    return view.order_facts(order) | {
        "plan": view.plan_facts(ctx, order),
        "address": order.address,
        "next": view.next_step(now),
        "steps": view.steps_of(now),
        "money": view.money_facts(ctx, order),
        "documents": view.document_facts(now),
        "delivery": view.stop_facts_of(now.stops.get(StopKind.DELIVERY)),
        "pickup": view.stop_facts_of(now.stops.get(StopKind.PICKUP)),
        "photos": view.photos_of(ctx, order.id, ["setup"]),
        "returns": view.return_facts(ctx, order),
        "messages": view.messages_of(ctx, order.id),
        "changes": view.change_facts(ctx, order.id),
        "can_change": can_change(ctx, order),
        "cancel": {"refund": str(refund.refund), "kept": str(refund.kept), "reason": refund.reason} if refund else None,
    }


def can_change(ctx: Context, order: Order) -> bool:
    """Until the rest is due. Afterwards the truck is planned, and a call is quicker."""
    return order.state == OrderState.BOOKED and ctx.today <= view.due_day(order, ctx.terms)


# ---------------------------------------------------------------- documents


def document(ctx: Context, order: Order, name: str) -> tuple[bytes, str]:
    """A PDF of an order that the caller has found with the rights of the customer, or of the office. Returns the file and its name."""
    number = f"F-{order.number}"
    kind, _, part = name.removesuffix(".pdf").partition("-")
    if kind == "quote" and not part and (order.quote_ends_on or order.state == OrderState.QUOTE):
        return quote_pdf(ctx, order), f"Quote {number}.pdf"
    if kind == "invoice" and not part and order.state in view.OPEN_STATES:
        return invoice_pdf(ctx, order), f"Invoice {number}.pdf"
    if kind == "receipt" and part.isdigit():
        entry = ctx.db.scalar(select(LedgerEntry).where(LedgerEntry.id == int(part), LedgerEntry.order_id == order.id))
        if entry and entry.kind in ("payment", "refund"):
            return receipt_pdf(ctx, order, entry), f"Receipt {number}.pdf"
    if kind == "contract" and part.isdigit():
        contract = ctx.db.scalar(select(Contract).where(Contract.order_id == order.id, Contract.version == int(part)))
        if contract:
            file = ctx.db.get(StoredFile, (ctx.workspace_id, contract.file_id))
            return content(file), f"Contract {number}, version {part}.pdf"
    raise not_found("document")


# ---------------------------------------------------------------- what the customer sends


def write_message(ctx: Context, order: Order, author: str, text: str) -> ThreadMessage:
    message = ThreadMessage(
        workspace_id=ctx.workspace_id, order_id=order.id, author=author, member_id=ctx.actor.member_id, text=text, created_at=ctx.now, seen_at=None
    )
    ctx.db.add(message)
    ctx.db.flush()
    return message


def open_change(ctx: Context, order_id: int) -> ChangeRequest | None:
    return ctx.db.scalar(select(ChangeRequest).where(ChangeRequest.order_id == order_id, ChangeRequest.state == "open").with_for_update())


def compare(ctx: Context, order: Order, plan: PlanDocument, discount: Decimal | None = None) -> dict[str, Any]:
    """What another drawing would change: pieces, stock and price. Saves nothing."""
    change = difference(ctx, order, plan, discount)
    looked = look_at(ctx, plan, own=uses_of(ctx, order.id), ways=False).model_dump(mode="json")
    # The price of an order follows what was agreed, not the price list of today.
    looked["price"] = price_out(change.quote).model_dump(mode="json")
    return looked | {
        "items": [{"code": item.code, "name": item.name, "old": item.old, "new": item.new} for item in change.items],
        "old_total": str(change.old_total), "new_total": str(change.new_total), "more": str(change.more),
    }  # fmt: skip


def ask_for_change(ctx: Context, order: Order, plan: PlanDocument, note: str) -> ChangeRequest:
    """The customer sends a changed drawing. A later wish replaces an open one. Nothing changes before the office says yes."""
    if not can_change(ctx, order):
        raise AppError(409, "too_late", f"This event is {STATE_WORDS[order.state].lower()}, and its trucks are planned. Please call us, and we will see.")
    change = difference(ctx, order, plan)
    if not change.items and change.more == 0 and plan.stored() == view.plan_facts(ctx, order)["document"]:
        raise AppError(422, "no_change", "This plan is the same as before. Move, add or remove something first.")
    wish = open_change(ctx, order.id)
    if wish is None:
        wish = ChangeRequest(workspace_id=ctx.workspace_id, order_id=order.id, state="open", document={}, old_total=0, new_total=0, created_at=ctx.now)
        ctx.db.add(wish)
    wish.document, wish.note, wish.old_total, wish.new_total, wish.created_at = plan.stored(), note, change.old_total, change.new_total, ctx.now
    ctx.db.flush()
    ctx.record("order", order.id, "change wished", dollars(change.old_total), f"{dollars(change.new_total)}. {note}".strip())
    return wish
