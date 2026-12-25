"""From a drawing to an order: hold everything, take the details, and give everything back when somebody cancels."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.core.errors import AppError, not_found
from app.data.people import EXAMPLE, EXAMPLE_PLACE
from app.domain.orders import STATE_WORDS, Cancellation, cancellation, may_become
from app.domain.prices import ZERO, dollars
from app.models import Customer, EntryKind, Order, OrderState, Plan, ReservationState, Zone
from app.schemas.plans import Ground, PlanDocument
from app.services import letters
from app.services.company_settings import with_agreed
from app.services.context import Actor, CompanyFacts, Context, work_in
from app.services.emails import write
from app.services.holds import end_hold, hold_for_checkout, release_expired
from app.services.ledger import add_entry, first_charge, money_of
from app.services.orders import (
    NotFree,
    agreed_with,
    change_order,
    customer_of,
    document_of,
    lock_order,
    new_order,
    order_by_code,
    set_state,
    version_of,
)
from app.services.payments import request_refund
from app.services.pricing import date_problem, quote_for
from app.services.stock import lock_and_check, note_refusals, release, reserve
from app.services.stops import cancel_stops


def book_plan(company: CompanyFacts, actor: Actor, plan_code: str) -> str:
    """Step 1 of a booking: checks everything again on the server and holds it. Returns the code of the order.

    A double click, the back button or a second tab finds the order that is already there.
    """
    release_expired(company)
    try:
        with work_in(company, actor) as ctx:
            # Two clicks on the same plan wait for each other here.
            plan = ctx.db.scalar(select(Plan).where(Plan.code == plan_code).with_for_update())
            if plan is None:
                raise not_found("plan")
            return _hold_plan(ctx, plan)
    except NotFree as refused:
        with work_in(company, actor) as ctx:
            note_refusals(ctx, refused.missing, refused.event_date)
        raise


def _hold_plan(ctx: Context, plan: Plan) -> str:
    document = PlanDocument.model_validate(plan.document)
    open_order = ctx.db.scalar(select(Order.id).where(Order.plan_id == plan.id, Order.state.in_([OrderState.HELD, OrderState.QUOTE])))
    if open_order is not None:
        return _continue(ctx, lock_order(ctx, open_order), document)
    problem = date_problem(ctx, document)
    if problem:
        raise AppError(422, "wrong_day", problem, {"event_date": problem})
    quote = quote_for(ctx, document)
    if quote.zone is None:
        raise AppError(
            422, "outside_area", "Our trucks do not drive to this ZIP code. Write to us, and we will see what is possible.", {"zip": "Outside our area."}
        )
    # Look first, with all locks, and write afterwards. The order number comes last, because everybody needs that row.
    missing = lock_and_check(ctx, quote.uses, document.answers.event_date)
    if missing:
        raise NotFree(missing, document.answers.event_date)
    order = new_order(ctx, document, quote, OrderState.HELD, plan)
    # Under the lock nothing can be missing here. If the lock is ever lost, there is still no order without its pieces.
    if missing := reserve(ctx, order, quote.uses, ReservationState.HELD):
        raise NotFree(missing, document.answers.event_date)
    hold_for_checkout(ctx, order)
    ctx.record("order", order.id, "started", "", f"{dollars(quote.total)}, everything held for the checkout")
    return order.code


def _continue(ctx: Context, order: Order, document: PlanDocument) -> str:
    """The order that belongs to this plan already. If the drawing has changed since, the order follows it."""
    is_quote = order.state == OrderState.QUOTE
    if document_of(version_of(ctx, order)) != document:
        change_order(ctx, order, document, "Changed by the customer before booking", keep_old=is_quote)
    if is_quote:
        accept_quote(ctx, order)
    hold_for_checkout(ctx, order)
    return order.code


def book_quote(company: CompanyFacts, actor: Actor, order_code: str) -> str:
    """The customer says yes to a quote of the office. A second click finds everything held already."""
    release_expired(company)
    with work_in(company, actor) as ctx:
        order = order_by_code(ctx, order_code, lock=True)
        if order.state == OrderState.QUOTE:
            accept_quote(ctx, order)
        elif order.state == OrderState.HELD:
            hold_for_checkout(ctx, order)
        return order.code


def accept_quote(ctx: Context, order: Order) -> None:
    """The customer says yes to a quote of the office. From now on everything is held."""
    if order.quote_ends_on and order.quote_ends_on < ctx.today:
        raise AppError(409, "quote_over", "This quote has ended. Write to us, and we will make a new one with today's prices.")
    document = document_of(version_of(ctx, order))
    quote = quote_for(ctx, document, order.discount_percent, agreed_with(order, version_of(ctx, order)))
    missing = reserve(ctx, order, quote.uses, ReservationState.HELD)
    if missing:
        raise NotFree(missing, order.event_date)
    set_state(ctx, order, OrderState.HELD)
    hold_for_checkout(ctx, order)


# ---------------------------------------------------------------- details


@dataclass(frozen=True, slots=True)
class Details:
    """What we need to know before the truck leaves."""

    name: str
    email: str
    phone: str
    address: str
    ground: Ground
    company_name: str = ""
    title: str = ""
    place: dict[str, Any] = field(default_factory=dict)


def example_details(ctx: Context, order: Order) -> Details:
    """An invented customer for the demo, with an address in the town of the plan."""
    zone, answers = ctx.db.get(Zone, (ctx.workspace_id, order.zone_id)), document_of(version_of(ctx, order)).answers
    address = f"{EXAMPLE['street']}, {zone.name if zone else ctx.terms.business.city}"
    title = f"{EXAMPLE['name'].split()[-1]} {answers.title.lower()}"
    return Details(EXAMPLE["name"], EXAMPLE["email"], EXAMPLE["phone"], address, Ground(answers.ground), "", title, dict(EXAMPLE_PLACE))


def save_details(ctx: Context, order: Order, details: Details) -> tuple[Customer, bool]:
    """Returns the customer, and whether this booking has created them.

    A typed email address proves nothing. So an existing customer record is linked, but never changed or shown. What was typed
    stays with this order.
    """
    if order.state != OrderState.HELD:
        raise AppError(409, "wrong_step", f"This order is {STATE_WORDS[order.state].lower()}. The details cannot change here any more.")
    email = details.email.lower()
    customer, is_new = ctx.db.scalar(select(Customer).where(Customer.email == email)), False
    if customer is None:
        is_new = True
        customer = Customer(
            workspace_id=ctx.workspace_id, name=details.name, company_name=details.company_name, email=email, phone=details.phone, created_at=ctx.now,
            kind="company" if details.company_name else "family",
        )  # fmt: skip
        ctx.db.add(customer)
        ctx.db.flush()
    order.customer_id, order.address, order.place = customer.id, details.address, details.place
    typed = {"name": details.name, "phone": details.phone, "company_name": details.company_name}
    order.contact = {} if all(getattr(customer, name) == value for name, value in typed.items()) else typed
    order.title = details.title or order.title
    if details.ground != order.ground:
        document = document_of(version_of(ctx, order))
        answers = document.answers.model_copy(update={"ground": details.ground})
        change_order(ctx, order, document.model_copy(update={"answers": answers}), "Ground changed during the booking", keep_old=False)
    hold_for_checkout(ctx, order)
    ctx.db.flush()
    return customer, is_new


# ---------------------------------------------------------------- cancelling

BEFORE_DELIVERY = (OrderState.QUOTE, OrderState.HELD, OrderState.BOOKED, OrderState.EXPIRED)


def cancel_terms(ctx: Context, order: Order) -> Cancellation:
    """The exact amount that would come back today."""
    paid = money_of(ctx, order.id).paid_now
    if order.needs_person == "paid_too_late":
        return Cancellation(paid, ZERO, "We could not keep your pieces, so you get everything back.")
    total, days_left = version_of(ctx, order).total, (order.event_date - ctx.today).days
    terms = with_agreed(ctx.terms, order.terms)
    return cancellation(total, paid, terms.booking.deposit_percent, days_left, terms.cancel)


def cancel(ctx: Context, order: Order, reason: str = "", refund: Decimal | None = None) -> Cancellation:
    """Frees everything at once and sends the money back. `refund` is an exception that the office makes, with a reason.

    The caller has locked the order.
    """
    if order.state not in BEFORE_DELIVERY or not may_become(order.state, OrderState.CANCELLED):
        raise AppError(409, "too_late", f"This order is {STATE_WORDS[order.state].lower()} and cannot be cancelled any more.")
    terms, money = cancel_terms(ctx, order), money_of(ctx, order.id)
    if refund is not None:
        if refund < 0 or refund > money.paid_now:
            raise AppError(422, "wrong_refund", f"The refund can be at most {dollars(money.paid_now)}.", {"refund": "Too much."})
        terms = Cancellation(refund, money.paid_now - refund, reason)
    release(ctx, order)
    end_hold(ctx, order.id, "cancelled")
    charge = first_charge(ctx, order.id)
    if charge and money.charged:
        add_entry(ctx, order.id, EntryKind.CORRECTION, -money.charged, "Order cancelled", f"cancel:{order.id}", corrects=charge.id)
    if terms.kept > 0:
        add_entry(ctx, order.id, EntryKind.FEE, terms.kept, "Kept after the cancellation", f"kept:{order.id}")
    if terms.refund > 0:
        request_refund(ctx, order, terms.refund, reason or "Order cancelled")
    cancel_stops(ctx, order.id)
    set_state(ctx, order, OrderState.CANCELLED)
    order.needs_person, order.closed_at = "", ctx.now
    if reason:
        ctx.record("order", order.id, "reason", "", reason)
    customer = customer_of(ctx, order)
    if customer:
        write(ctx, "cancelled", letters.cancelled(order, terms.refund, terms.reason), customer.name, customer.email, order)
    return terms


def cancel_by_customer(company: CompanyFacts, actor: Actor, order_code: str, expected: Decimal) -> Cancellation:
    """The customer has seen an amount and confirmed it. If it is another one by now, they see the new one first."""
    with work_in(company, actor) as ctx:
        order = order_by_code(ctx, order_code, lock=True)
        terms = cancel_terms(ctx, order)
        if terms.refund != expected:
            raise AppError(409, "other_amount", f"By now {dollars(terms.refund)} would come back. Please look at it again.", refund=str(terms.refund))
        return cancel(ctx, order)
