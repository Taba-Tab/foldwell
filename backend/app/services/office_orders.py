"""Orders as the office works with them: finding, reading, quotes, changes, reminders and the ways out of a problem."""

from collections.abc import Mapping
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import String, cast, func, select

from app.core.clock import day_text, local_day, moment_text
from app.core.errors import AppError, not_found
from app.domain.orders import STATE_WORDS
from app.domain.prices import ZERO, dollars
from app.models import (
    ChangeRequest,
    Customer,
    Inquiry,
    InquiryState,
    LedgerEntry,
    Member,
    MemberRole,
    OpenPoint,
    Order,
    OrderState,
    OrderVersion,
    Refund,
    ReservationState,
    StopState,
    ThreadMessage,
    Trip,
    Truck,
)
from app.schemas.plans import PlanDocument
from app.services import letters
from app.services import order_view as view
from app.services.activity import history_of
from app.services.booking import cancel_terms
from app.services.confirm import book
from app.services.context import Context
from app.services.contracts import contract_of
from app.services.emails import last_written, write
from app.services.holds import hold_by_office, open_hold
from app.services.inbox import mark_answered
from app.services.ledger import money_of, money_of_many
from app.services.orders import (
    CHANGEABLE,
    Difference,
    NotFree,
    agreed_with,
    change_order,
    customer_of,
    lines_of,
    new_order,
    set_state,
    version_of,
)
from app.services.payments import refundable, request_refund
from app.services.pricing import date_problem, quote_for
from app.services.returns import crew_counts
from app.services.search import fits
from app.services.stock import reserve
from app.services.stops import plan_stops, stops_of
from app.services.trucks import card, crew_of, place_notes, stop_facts

PAGE = 25
PLAN_AHEAD = 14  # days. Before that, nobody has to think about trucks.
# The filters above the list. "open" is everything that still needs work.
FILTERS: Mapping[str, tuple[OrderState, ...]] = {
    "open": (OrderState.QUOTE, OrderState.HELD, OrderState.BOOKED, OrderState.DELIVERED, OrderState.PICKED_UP),
    "quote": (OrderState.QUOTE, OrderState.HELD),
    "booked": (OrderState.BOOKED,),
    "out": (OrderState.DELIVERED, OrderState.PICKED_UP),
    "closed": (OrderState.CLOSED,),
    "ended": (OrderState.EXPIRED, OrderState.CANCELLED),
}


# ---------------------------------------------------------------- the list


def search(ctx: Context, text: str = "", state: str = "", when: str = "", page: int = 1) -> dict[str, Any]:
    """One page of orders with their open money, found by number, name, email, title or place."""
    found = _with_text(_with_customer(), text.strip())
    if state == "overdue":
        found = found.where(_is_overdue(ctx))
    elif state == "person":
        found = found.where(Order.needs_person != "")
    elif state in FILTERS:
        found = found.where(Order.state.in_(FILTERS[state]))
    if when == "past":
        found = found.where(Order.event_date < ctx.today).order_by(Order.event_date.desc(), Order.number.desc())
    elif when == "coming":
        found = found.where(Order.event_date >= ctx.today).order_by(Order.event_date, Order.number)
    else:
        found = found.order_by(Order.created_at.desc(), Order.number.desc())
    count = ctx.db.scalar(select(func.count()).select_from(found.order_by(None).subquery())) or 0
    return {
        "count": count,
        "page": page,
        "pages": max(1, -(-count // PAGE)),
        "orders": _lines(ctx, found.limit(PAGE).offset((max(page, 1) - 1) * PAGE)),
    }


def orders_of(ctx: Context, customer_id: int) -> list[dict[str, Any]]:
    """All orders of one customer, the latest event first."""
    return _lines(ctx, _with_customer().where(Order.customer_id == customer_id).order_by(Order.event_date.desc(), Order.number.desc()))


def _with_customer() -> Any:
    return (
        select(Order, Customer.name, Customer.company_name, OrderVersion.total)
        .outerjoin(Customer, Customer.id == Order.customer_id)
        .join(OrderVersion, (OrderVersion.order_id == Order.id) & (OrderVersion.number == Order.version))
    )


def _lines(ctx: Context, found: Any) -> list[dict[str, Any]]:
    rows = ctx.db.execute(found).all()
    money = money_of_many(ctx, [row.Order.id for row in rows])
    return [
        view.order_facts(row.Order)
        | {
            "customer": row.company_name or row.name or "",
            "total": str(row.total),
            "balance": str(money[row.Order.id].balance if row.Order.id in money else ZERO),
            "is_overdue": row.Order.id in money and view.is_overdue(row.Order, money[row.Order.id], ctx.today),
        }
        for row in rows
    ]


def _with_text(found: Any, text: str) -> Any:
    number = text.upper().removeprefix("F-")
    if number.isdigit():
        return found.where(cast(Order.number, String).startswith(number))
    return found.where(*fits(text, Order.title, Order.address, Customer.name, Customer.company_name, Customer.email))


def _is_overdue(ctx: Context) -> Any:
    balance = select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(LedgerEntry.order_id == Order.id).correlate(Order).scalar_subquery()
    return Order.state.in_(view.OPEN_STATES) & (view.DUE_DAY < ctx.today) & (balance > 0)


# ---------------------------------------------------------------- one order


def detail(ctx: Context, order: Order) -> dict[str, Any]:
    now, customer, hold = view.situation_of(ctx, order), customer_of(ctx, order), open_hold(ctx, order.id)
    terms = cancel_terms(ctx, order) if order.state in (OrderState.BOOKED, OrderState.EXPIRED, OrderState.HELD, OrderState.QUOTE) else None
    contract = contract_of(ctx, order)
    reminded = last_written(ctx, "reminder", [order.id]).get(order.id)
    is_owner = ctx.actor.role == MemberRole.OWNER
    return view.order_facts(order) | {
        "source": order.source,
        "customer": customer_facts(customer) if customer else None,
        # Typed for this event only. The office decides whether the record of the customer has to change.
        "contact": order.contact or None,
        "address": order.address,
        "place": order.place,
        "place_notes": place_notes(order.place),
        "ground": order.ground,
        "options": order.options,
        "discount": {"percent": str(order.discount_percent), "reason": order.discount_reason},
        "most_discount": "100" if is_owner else str(ctx.terms.prices.office_discount_max),
        "plan": view.plan_facts(ctx, order),
        "steps": view.steps_of(now),
        "money": view.money_facts(ctx, order)
        | {
            "can_refund": str(sum((left for _, left in refundable(ctx, order.id)), ZERO)),
            "reminded_at": reminded.isoformat() if reminded else None,
        },
        "documents": view.document_facts(now),
        "is_signed": contract is not None,
        "hold": {"until": hold.until.isoformat(), "kind": hold.kind, "reason": hold.reason} if hold else None,
        "quote_ends_on": order.quote_ends_on.isoformat() if order.quote_ends_on else None,
        "stops": _stops(ctx, order),
        "points": points_of(ctx, order.id),
        "photos": view.photos_of(ctx, order.id),
        "returns": view.return_facts(ctx, order) | {"sent": _sent(ctx, order), "crew": crew_counts(ctx, order.id)},
        "messages": view.messages_of(ctx, order.id),
        "changes": view.change_facts(ctx, order.id),
        "history": history_of(ctx, "order", order.id),
        "versions": _versions(ctx, order.id),
        "cancel": {"refund": str(terms.refund), "kept": str(terms.kept), "reason": terms.reason, "paid": str(now.money.paid_now)} if terms else None,
        "can_change": order.state in CHANGEABLE,
    }


def customer_facts(customer: Customer) -> dict[str, Any]:
    return {
        "id": customer.id, "name": customer.name, "company_name": customer.company_name, "email": customer.email, "phone": customer.phone,
        "note": customer.note,
    }  # fmt: skip


def _sent(ctx: Context, order: Order) -> list[dict[str, Any]]:
    """What the warehouse has to count."""
    return [{"item_id": line.item_id, "code": line.code, "name": line.name, "count": line.quantity} for line in lines_of(ctx, order) if line.kind == "item"]


def _stops(ctx: Context, order: Order) -> list[dict[str, Any]]:
    stops = list(stops_of(ctx, order.id).values())
    trips = {trip.id: (trip, name) for trip, name in ctx.db.execute(_trips_of([stop.trip_id for stop in stops if stop.trip_id]))}
    crews, found = crew_of(ctx, trips), []
    for facts in sorted(stop_facts(ctx, stops), key=lambda fact: (fact.stop.day, fact.stop.id)):
        trip = trips.get(facts.stop.trip_id or 0)
        found.append(
            card(facts)
            | {
                "needs_truck": trip is None and facts.stop.state == StopState.PLANNED and facts.stop.day <= ctx.today + timedelta(days=PLAN_AHEAD),
                "truck": trip[1] if trip else "",
                "crew": [member.name for member in crews.get(facts.stop.trip_id or 0, [])],
                "signed_by": facts.stop.signed_by,
                "signature": facts.stop.signature,
                "done_at": facts.stop.done_at.isoformat() if facts.stop.done_at else None,
            }
        )
    return found


def _trips_of(trip_ids: list[int]) -> Any:
    return select(Trip, Truck.name).join(Truck, Truck.id == Trip.truck_id).where(Trip.id.in_(trip_ids))


def points_of(ctx: Context, order_id: int) -> list[dict[str, Any]]:
    rows = ctx.db.scalars(select(OpenPoint).where(OpenPoint.order_id == order_id).order_by(OpenPoint.solved_at.is_not(None), OpenPoint.id.desc()))
    return [{"id": row.id, "kind": row.kind, "text": row.text, "at": row.created_at.isoformat(), "is_solved": row.solved_at is not None} for row in rows]


def _versions(ctx: Context, order_id: int) -> list[dict[str, Any]]:
    rows = (
        select(OrderVersion, Member.name)
        .outerjoin(Member, Member.id == OrderVersion.member_id)
        .where(OrderVersion.order_id == order_id)
        .order_by(OrderVersion.number.desc())
    )
    return [
        {"number": version.number, "total": str(version.total), "reason": version.reason, "at": version.created_at.isoformat(), "by": name or ""}
        for version, name in ctx.db.execute(rows)
    ]


# ---------------------------------------------------------------- quotes and changes


def check_discount(ctx: Context, percent: Decimal, reason: str) -> None:
    """The office gives up to a limit, with a reason. The owner decides about everything above it."""
    if percent <= 0:
        return
    most = ctx.terms.prices.office_discount_max
    if percent > most and ctx.actor.role != MemberRole.OWNER:
        raise AppError(403, "too_much_discount", f"You can give up to {most.normalize():f}%. Only the owner can give more.", {"discount": f"At most {most}%."})
    if len(reason.strip()) < 3:
        raise AppError(422, "no_reason", "Please write why this customer gets a discount.", {"discount_reason": "A few words are enough."})


def make_quote(
    ctx: Context, document: PlanDocument, person: Mapping[str, str], discount: Decimal = ZERO, discount_reason: str = "", words: str = "",
    inquiry: Inquiry | None = None,
) -> Order:  # fmt: skip
    """A quote with its own page and email. It holds nothing, and it says so. The answer to a message comes in the language of the message."""
    check_discount(ctx, discount, discount_reason)
    problem = date_problem(ctx, document)
    if problem:
        raise AppError(422, "wrong_day", problem, {"event_date": problem})
    quote = quote_for(ctx, document, discount)
    if quote.zone is None:
        raise AppError(422, "outside_area", "Our trucks do not drive to this ZIP code, so there is no price for the delivery.", {"zip": "Outside our area."})
    customer = find_or_add_customer(ctx, **person)
    order = new_order(ctx, document, quote, OrderState.QUOTE, source="inbox" if inquiry else "office")
    order.customer_id, order.discount_percent, order.discount_reason = customer.id, discount, discount_reason
    order.quote_ends_on = ctx.today + timedelta(days=ctx.terms.booking.quote_days)
    ctx.record("order", order.id, "quote sent", "", f"{dollars(quote.total)}, good until {day_text(order.quote_ends_on, year=True)}")
    if discount > 0:
        ctx.record("order", order.id, "discount", "", f"{discount.normalize():f}%. {discount_reason}")
    language = inquiry.language if inquiry else "en"
    if inquiry:
        inquiry.order_id = order.id
        mark_answered(ctx, inquiry, InquiryState.QUOTED, words)
        customer.language = customer.language if customer.language != "en" else language
    write(ctx, "quote", letters.quote(order, quote.total, words, language), customer.name, customer.email, order)
    return order


def find_or_add_customer(ctx: Context, name: str, email: str, phone: str = "", company_name: str = "") -> Customer:
    email = email.strip().lower()
    customer = ctx.db.scalar(select(Customer).where(Customer.email == email))
    if customer is None:
        kind = "company" if company_name else "family"
        customer = Customer(workspace_id=ctx.workspace_id, name=name, email=email, phone=phone, company_name=company_name, kind=kind, created_at=ctx.now)
        ctx.db.add(customer)
        ctx.db.flush()
    return customer


def change_by_office(ctx: Context, order: Order, document: PlanDocument, reason: str, discount: Decimal | None, discount_reason: str) -> Difference:
    if discount is not None and discount != order.discount_percent:
        check_discount(ctx, discount, discount_reason)
        ctx.record("order", order.id, "discount", f"{order.discount_percent.normalize():f}%", f"{discount.normalize():f}%. {discount_reason}")
        order.discount_reason = discount_reason
    else:
        discount = None
    return change_order(ctx, order, document, reason, discount)


def answer_change(ctx: Context, order: Order, change_id: int, accept: bool, answer: str) -> None:
    """Yes makes a new version with the drawing of the customer. No leaves everything as it was."""
    wish = ctx.db.scalar(select(ChangeRequest).where(ChangeRequest.id == change_id, ChangeRequest.order_id == order.id).with_for_update())
    if wish is None:
        raise not_found("change")
    if wish.state != "open":
        raise AppError(409, "answered", "Somebody has answered this wish already.")
    if accept:
        change_order(ctx, order, PlanDocument.model_validate(wish.document), "Wish of the customer")
    wish.state, wish.answer, wish.answered_at, wish.member_id = "accepted" if accept else "refused", answer, ctx.now, ctx.actor.member_id
    if not accept:
        ctx.record("order", order.id, "change refused", dollars(wish.new_total), answer)
    _tell(ctx, order, "change_answer", letters.change_answer(order, accept, answer, version_of(ctx, order).total))


# ---------------------------------------------------------------- holding, booking, reminding


def hold_quote(ctx: Context, order: Order, days: int, reason: str) -> None:
    """The office keeps the pieces for a customer who needs some more days."""
    most = ctx.terms.booking.office_hold_days
    if days > most:
        raise AppError(422, "too_long", f"Pieces can be held for up to {most} days.", {"days": f"At most {most}."})
    if order.state not in (OrderState.QUOTE, OrderState.HELD):
        raise AppError(409, "wrong_step", f"This order is {STATE_WORDS[order.state].lower()}. Only a quote can be held.")
    if order.state == OrderState.QUOTE:
        version = version_of(ctx, order)
        quote = quote_for(ctx, PlanDocument.model_validate(version.document), order.discount_percent, agreed_with(order, version))
        missing = reserve(ctx, order, quote.uses, ReservationState.HELD)
        if missing:
            raise NotFree(missing, order.event_date)
        set_state(ctx, order, OrderState.HELD)
    until = hold_by_office(ctx, order, days, reason)
    ctx.record("order", order.id, "held by the office", "", f"until {day_text(until.date(), year=True)}. {reason}")


def try_again(ctx: Context, order: Order) -> None:
    """Something has become free, or the plan was changed. Then the money that is already here books the order."""
    if order.needs_person != "paid_too_late":
        raise AppError(409, "wrong_step", "This order is not waiting for free pieces.")
    missing = book(ctx, order)
    if missing:
        raise NotFree(missing, order.event_date)


def send_money_back(ctx: Context, order: Order) -> Decimal:
    """For a payment that has no order any more, and for a refund that did not arrive."""
    if order.needs_person == "refund_failed":
        failed = ctx.db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.order_id == order.id, Refund.state == "failed")) or ZERO
        for refund in ctx.db.scalars(select(Refund).where(Refund.order_id == order.id, Refund.state == "failed").with_for_update()):
            refund.state = "repeated"
        amount = request_refund(ctx, order, Decimal(failed), "Second try")
    elif order.needs_person == "paid_after_cancel":
        amount = request_refund(ctx, order, sum((left for _, left in refundable(ctx, order.id)), ZERO), "Paid after the cancellation")
    else:
        raise AppError(409, "wrong_step", "Nothing has to go back at the moment.")
    order.needs_person = ""
    order.revision += 1
    return amount


def refund(ctx: Context, order: Order, amount: Decimal, reason: str) -> None:
    """An exception by the office. The ledger entry follows when the provider has confirmed it."""
    possible = sum((left for _, left in refundable(ctx, order.id)), ZERO)
    if amount > possible:
        raise AppError(422, "wrong_refund", f"At most {dollars(possible)} can go back.", {"amount": f"At most {dollars(possible)}."})
    request_refund(ctx, order, amount, reason)
    order.revision += 1


def remind(ctx: Context, order: Order) -> str:
    """One friendly email about the most important open thing. Returns what it was about."""
    last = last_written(ctx, "reminder", [order.id]).get(order.id)
    if last and local_day(last) == ctx.today:
        raise AppError(409, "reminded_today", f"They got a reminder today at {moment_text(last)}. One a day is enough.")
    money, total = money_of(ctx, order.id), version_of(ctx, order).total
    if order.state == OrderState.BOOKED and contract_of(ctx, order) is None:
        _tell(ctx, order, "reminder", letters.to_sign(order, total))
        subject = "the signature"
    elif order.state in view.OPEN_STATES and money.balance > 0:
        due = view.due_day(order)
        _tell(ctx, order, "reminder", letters.reminder(order, total, money, due, due < ctx.today))
        subject = f"the open {dollars(money.balance)}"
    else:
        raise AppError(409, "nothing_open", "Nothing is open, so there is nothing to remind of.")
    ctx.record("order", order.id, "reminder sent", "", f"About {subject}")
    return subject


def _tell(ctx: Context, order: Order, kind: str, letter: letters.Letter) -> None:
    customer = customer_of(ctx, order)
    if customer:
        write(ctx, kind, letter, customer.name, customer.email, order)


# ---------------------------------------------------------------- small things


def write_to_customer(ctx: Context, order: Order, text: str) -> None:
    ctx.db.add(ThreadMessage(workspace_id=ctx.workspace_id, order_id=order.id, author="office", member_id=ctx.actor.member_id, text=text, created_at=ctx.now))
    mark_seen(ctx, order.id)
    _tell(ctx, order, "message", letters.new_message(order))


def mark_seen(ctx: Context, order_id: int) -> None:
    unread = select(ThreadMessage).where(ThreadMessage.order_id == order_id, ThreadMessage.author == "customer", ThreadMessage.seen_at.is_(None))
    for message in ctx.db.scalars(unread):
        message.seen_at = ctx.now


def solve_point(ctx: Context, point_id: int, note: str = "") -> int | None:
    """Returns the order it belongs to."""
    point = ctx.db.scalar(select(OpenPoint).where(OpenPoint.id == point_id).with_for_update())
    if point is None:
        raise not_found("point")
    if point.solved_at is None:
        point.solved_at, point.solved_by = ctx.now, ctx.actor.member_id
        if point.order_id:
            ctx.record("order", point.order_id, "problem solved", point.text, note)
    return point.order_id


def save_contact(ctx: Context, order: Order, values: Mapping[str, Any]) -> None:
    """Name, phone, address and the answers for the crew. Every real change is written into the history."""
    customer, contact = customer_of(ctx, order), dict(order.contact)
    for thing, names in ((customer, ("name", "phone", "company_name")), (order, ("address", "title"))):
        for name in names:
            old = contact.get(name, getattr(thing, name, None))
            if thing is None or old == values[name]:
                continue
            ctx.record("order", order.id, name.replace("_", " "), old, values[name])
            if name in contact:
                contact[name] = values[name]
            else:
                setattr(thing, name, values[name])
    order.contact = contact
    if order.place != values["place"]:
        ctx.record("order", order.id, "answers for the crew", "; ".join(place_notes(order.place)), "; ".join(place_notes(values["place"])))
        order.place = dict(values["place"])
    order.revision += 1
    if order.state == OrderState.BOOKED:
        plan_stops(ctx, order)
