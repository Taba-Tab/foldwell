"""One booking on its way from the plan to the payment, as the booking pages show it."""

from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.core.settings import get_settings
from app.data.terms import PERMIT_PAGE, permit_note
from app.domain.prices import dollars
from app.domain.scribble import scribble
from app.models import Order, OrderState, Payment, PaymentState, Plan
from app.services import order_view as view
from app.services.booking import cancel_terms, example_details
from app.services.context import Context
from app.services.contracts import contract_of, contract_out
from app.services.documents import tents_of, terms_of
from app.services.holds import open_hold
from app.services.orders import Contact, contact_of, customer_of
from app.services.payments import DEPOSIT, REST, due_now


def step_of(ctx: Context, order: Order) -> str:
    """Where the customer has to go on."""
    if order.needs_person == "paid_too_late":
        return "paid_too_late"
    if order.state == OrderState.HELD:
        if order.customer_id is None or not order.address:
            return "details"
        return "pay" if contract_of(ctx, order) else "contract"
    if order.state == OrderState.BOOKED and contract_of(ctx, order) is None:
        return "contract"
    return {OrderState.QUOTE: "quote", OrderState.EXPIRED: "expired", OrderState.CANCELLED: "cancelled"}.get(order.state, "booked")


def booking_out(ctx: Context, order: Order, is_mine: bool) -> dict[str, Any]:
    """Everybody with the link sees plan and price. Name, address and contract belong to the browser that made the booking."""
    step, hold = step_of(ctx, order), open_hold(ctx, order.id)
    plan_code = ctx.db.scalar(select(Plan.code).where(Plan.id == order.plan_id)) if order.plan_id else None
    out = view.order_facts(order) | {
        "step": step,
        "is_mine": is_mine,
        "plan": view.plan_facts(ctx, order),
        "plan_code": plan_code or "",
        "held_until": hold.until.isoformat() if hold else None,
        "quote_ends_on": order.quote_ends_on.isoformat() if order.quote_ends_on else None,
        "quote_over": bool(order.quote_ends_on and order.quote_ends_on < ctx.today),
        "due": due_facts(ctx, order),
        "due_on": view.due_day(order).isoformat(),
        "business": {"name": ctx.terms.business.name, "phone": ctx.terms.business.phone, "email": ctx.terms.business.email},
    }
    if not is_mine:
        return out
    customer, contract, sqft = customer_of(ctx, order), contract_of(ctx, order), tents_of(ctx, order)
    contact = contact_of(order, customer)
    terms = cancel_terms(ctx, order) if order.state in (OrderState.HELD, OrderState.EXPIRED, OrderState.BOOKED) else None
    return out | {
        "details": {
            "name": contact.name, "email": customer.email, "phone": contact.phone, "company_name": contact.company_name, "address": order.address,
            "ground": order.ground, "title": order.title, "place": order.place,
        } if customer and contact else None,
        "contract": contract_out(contract),
        "terms": [{"title": title, "text": text} for title, text in terms_of(ctx, order)],
        "permit": {"text": permit_note(sqft), "link": PERMIT_PAGE} if permit_note(sqft) else None,
        "money": view.money_facts(ctx, order),
        "options": order.options,
        "free_until": (order.event_date - timedelta(days=order.terms["full_refund_days"])).isoformat(),
        "cancel": {"refund": str(terms.refund), "kept": str(terms.kept), "reason": terms.reason} if terms else None,
        "example": example_of(ctx, order, contact) if get_settings().demo_mode and order.state == OrderState.HELD else None,
    }  # fmt: skip


def example_of(ctx: Context, order: Order, contact: Contact | None) -> dict[str, Any]:
    """In the demo nobody has to type: one button fills in an invented customer, and later a signature."""
    details = example_details(ctx, order)
    return {"details": asdict(details), "signature": scribble(contact.name if contact else details.name)}


def due_facts(ctx: Context, order: Order) -> dict[str, Any] | None:
    if order.state != OrderState.HELD:
        return None
    amount, purpose = due_now(ctx, order)
    total = view.version_total(ctx, order)
    words = f"{dollars(amount)} now, {dollars(total - amount)} later." if purpose == DEPOSIT else f"{dollars(amount)} now, because the event is close."
    return {"amount": str(amount), "purpose": purpose, "rest": str(total - amount), "words": words}


def payment_out(ctx: Context, order: Order, payment_id: int) -> dict[str, Any]:
    """For the page after the payment. It asks until the state is no longer open."""
    payment = ctx.db.scalar(select(Payment).where(Payment.id == payment_id, Payment.order_id == order.id))
    state = payment.state if payment else "unknown"
    return {
        "state": state, "amount": str(payment.amount if payment else Decimal(0)), "is_rest": bool(payment and payment.purpose == REST),
        "order_state": order.state, "needs_person": order.needs_person, "is_final": state != PaymentState.OPEN,
    }  # fmt: skip
