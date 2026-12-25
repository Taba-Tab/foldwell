"""The people we work for: who they are, what they have booked, what they wrote, and what is still open."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy import delete, func, or_, select, update

from app.core.errors import AppError, not_found
from app.domain.prices import ZERO
from app.models import Customer, EntryKind, Inquiry, LedgerEntry, LoginSession, Order, OrderState, SignInLink
from app.services.activity import history_of
from app.services.context import Context
from app.services.inbox_view import facts_of
from app.services.office_orders import PAGE, orders_of
from app.services.search import fits

KINDS = {"family": "Family", "company": "Company", "school": "School", "planner": "Wedding planner"}
LANGUAGES = {"en": "English", "es": "Spanish"}
# An event that has really been booked. Quotes and orders that ran out are not one.
BOOKED = (OrderState.BOOKED, OrderState.DELIVERED, OrderState.PICKED_UP, OrderState.CLOSED)
OWED = (EntryKind.CHARGE, EntryKind.FEE, EntryKind.CORRECTION)
LABELS = {"name": "name", "company_name": "company", "email": "email", "phone": "phone", "kind": "kind", "language": "language", "note": "note"}


def with_money() -> Any:
    """Customers with the number of their events and all their money, added up by the database."""
    events = (
        select(Order.customer_id, func.count().label("count"), func.max(Order.event_date).label("last"))
        .where(Order.state.in_(BOOKED)).group_by(Order.customer_id).subquery()
    )  # fmt: skip
    money = (
        select(
            Order.customer_id, func.sum(LedgerEntry.amount).label("open"),
            func.sum(LedgerEntry.amount).filter(LedgerEntry.kind.in_(OWED)).label("total"),
        ).join(LedgerEntry, LedgerEntry.order_id == Order.id).group_by(Order.customer_id).subquery()
    )  # fmt: skip
    count, total, balance = func.coalesce(events.c.count, 0), func.coalesce(money.c.total, ZERO), func.coalesce(money.c.open, ZERO)
    return (
        select(Customer, count.label("events"), events.c.last.label("last"), total.label("total"), balance.label("open"))
        .outerjoin(events, events.c.customer_id == Customer.id)
        .outerjoin(money, money.c.customer_id == Customer.id)
    )


def listing(ctx: Context, text: str = "", kind: str = "", sort: str = "", page: int = 1) -> dict[str, Any]:
    found = with_money().where(*fits(text, Customer.name, Customer.company_name, Customer.email, Customer.phone))
    last, total, balance = (found.selected_columns[name] for name in ("last", "total", "open"))
    if kind in KINDS:
        found = found.where(Customer.kind == kind)
    elif kind == "open":
        found = found.where(balance > 0)
    orders = {"last": (last.desc().nulls_last(),), "total": (total.desc(),), "open": (balance.desc(),)}
    number = ctx.db.scalar(select(func.count()).select_from(found.subquery())) or 0
    rows = ctx.db.execute(found.order_by(*orders.get(sort, ()), Customer.name, Customer.id).limit(PAGE).offset((max(page, 1) - 1) * PAGE)).all()
    return {
        "count": number,
        "page": page,
        "pages": max(1, -(-number // PAGE)),
        "customers": [
            contact(row.Customer) | {"events": row.events, "last": row.last, "total": f"{row.total:.2f}", "open": f"{row.open:.2f}"} for row in rows
        ],
    }  # fmt: skip


def contact(customer: Customer) -> dict[str, Any]:
    return {"id": customer.id} | {name: getattr(customer, name) for name in LABELS}


def get_customer(ctx: Context, customer_id: int, lock: bool = False) -> Customer:
    asked = select(Customer).where(Customer.id == customer_id)
    customer = ctx.db.scalar(asked.with_for_update() if lock else asked)
    if customer is None:
        raise not_found("customer")
    return customer


def detail(ctx: Context, customer: Customer) -> dict[str, Any]:
    orders = orders_of(ctx, customer.id)
    letters = select(Inquiry).where(or_(func.lower(Inquiry.email) == customer.email, Inquiry.order_id.in_([order["id"] for order in orders])))
    return contact(customer) | {
        "since": customer.created_at,
        "orders": orders,
        "messages": [facts_of(inquiry) for inquiry in ctx.db.scalars(letters.order_by(Inquiry.received_at.desc()).limit(20))],
        "history": history_of(ctx, "customer", customer.id, 20),
        "choices": {"kinds": list(KINDS.items()), "languages": list(LANGUAGES.items())},
    }


def save(ctx: Context, customer: Customer, values: Mapping[str, str]) -> None:
    """Every real change goes into the history. A new email address closes the portal for everybody who came in with the old one."""
    values = dict(values) | {"email": values["email"].lower()}
    if values["email"] != customer.email:
        other = ctx.db.scalar(select(Customer).where(Customer.email == values["email"]))
        if other:
            words = f"{other.name} uses this address already."
            raise AppError(409, "email_taken", f"{words} Each address belongs to one customer.", {"email": words})
        _close_portal(ctx, customer.id)
    for name, label in LABELS.items():
        old, new = getattr(customer, name), values[name]
        if old != new:
            names = KINDS if name == "kind" else LANGUAGES if name == "language" else {}
            ctx.record("customer", customer.id, label, names.get(old, old), names.get(new, new))
            setattr(customer, name, new)
    ctx.db.flush()


def _close_portal(ctx: Context, customer_id: int) -> None:
    mine = LoginSession.workspace_id == ctx.workspace_id, LoginSession.customer_id == customer_id
    ctx.db.execute(update(LoginSession).where(*mine).values(customer_id=None, is_proven=True))
    ctx.db.execute(delete(SignInLink).where(SignInLink.workspace_id == ctx.workspace_id, SignInLink.customer_id == customer_id))
