"""Orders: their numbers, versions, steps and changes. An order always keeps the drawing and the prices that were agreed."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select, text

from app.core.clock import day_text
from app.core.errors import AppError, not_found
from app.core.security import new_code
from app.domain.orders import STATE_WORDS, balance_due_on, may_become
from app.domain.prices import dollars
from app.models import Activity, Contract, Customer, EntryKind, Order, OrderLine, OrderState, OrderVersion, Plan, ReservationState
from app.schemas.plans import PlanDocument
from app.services.catalog import load_catalog
from app.services.company_settings import agreed_terms
from app.services.context import Context
from app.services.ledger import add_entry, first_charge
from app.services.pricing import Quote, quote_for, stored_price
from app.services.stock import Shortage, reserve, shortages, uses_of
from app.services.stops import plan_stops

NEXT_NUMBER = text("""
    INSERT INTO counter (workspace_id, name, value) VALUES (:workspace, :name, :start)
    ON CONFLICT (workspace_id, name) DO UPDATE SET value = counter.value + 1 RETURNING value
""")


def next_number(ctx: Context, name: str, start: int) -> int:
    """The next number without a gap. The row stays locked until the order is saved, so this comes last."""
    return int(ctx.db.execute(NEXT_NUMBER, {"workspace": ctx.workspace_id, "name": name, "start": start}).scalar_one())


# ---------------------------------------------------------------- finding


def lock_order(ctx: Context, order_id: int) -> Order:
    """Everybody who changes an order locks it first. Always the first lock of a transaction."""
    order = ctx.db.scalar(select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True))
    if order is None:
        raise not_found("order")
    return order


def order_by_code(ctx: Context, code: str, lock: bool = False) -> Order:
    found = select(Order).where(Order.code == code)
    order = ctx.db.scalar(found.with_for_update().execution_options(populate_existing=True) if lock else found)
    if order is None:
        raise not_found("booking")
    return order


def version_of(ctx: Context, order: Order, number: int | None = None) -> OrderVersion:
    wanted = select(OrderVersion).where(OrderVersion.order_id == order.id, OrderVersion.number == (number or order.version))
    version = ctx.db.scalar(wanted)
    if version is None:
        raise not_found("version")
    return version


def lines_of(ctx: Context, order: Order, number: int | None = None) -> list[OrderLine]:
    lines = select(OrderLine).where(OrderLine.order_id == order.id, OrderLine.version == (number or order.version)).order_by(OrderLine.position)
    return list(ctx.db.scalars(lines))


def document_of(version: OrderVersion) -> PlanDocument:
    return PlanDocument.model_validate(version.document)


def customer_of(ctx: Context, order: Order) -> Customer | None:
    return ctx.db.get(Customer, (ctx.workspace_id, order.customer_id)) if order.customer_id else None


@dataclass(frozen=True, slots=True)
class Contact:
    """Whom the crew meets, and whose name stands on the contract."""

    name: str
    phone: str
    company_name: str


def contact_of(order: Order, customer: Customer | None) -> Contact | None:
    """What was typed for this event comes first. Otherwise it is what we know about the customer."""
    if customer is None:
        return None
    return Contact(**order.contact) if order.contact else Contact(customer.name, customer.phone, customer.company_name)


# ---------------------------------------------------------------- making and changing


def new_order(ctx: Context, document: PlanDocument, quote: Quote, state: OrderState, plan: Plan | None = None, source: str = "website") -> Order:
    order = Order(
        workspace_id=ctx.workspace_id, number=next_number(ctx, "order", 1001), code=new_code(), state=state, source=source, title=document.answers.title,
        event_kind=document.answers.kind, guests=document.answers.guests, event_date=document.answers.event_date, delivery_day=quote.delivery_day,
        pickup_day=quote.pickup_day, plan_id=plan.id if plan else None, zone_id=quote.zone.id if quote.zone else None, zip=document.answers.zip,
        ground=document.answers.ground, options=document.answers.options.model_dump(), terms=agreed_terms(ctx.terms), created_at=ctx.now,
    )  # fmt: skip
    ctx.db.add(order)
    ctx.db.flush()
    write_version(ctx, order, document, quote, "First version")
    return order


def write_version(ctx: Context, order: Order, document: PlanDocument, quote: Quote, reason: str) -> OrderVersion:
    """Freezes drawing, lines and price. Older versions stay readable."""
    version = OrderVersion(
        workspace_id=ctx.workspace_id, order_id=order.id, number=order.version, document=document.stored(), price=stored_price(quote), total=quote.total,
        reason=reason, member_id=ctx.actor.member_id, created_at=ctx.now,
    )  # fmt: skip
    ctx.db.add(version)
    ctx.db.add_all(
        OrderLine(
            workspace_id=ctx.workspace_id, order_id=order.id, version=order.version, position=position, kind=line.kind, item_id=line.item_id, code=line.code,
            name=line.name, quantity=line.quantity, unit_price=line.unit_price, amount=line.amount, rule=line.rule,
        )
        for position, line in enumerate(quote.price.lines)
    )  # fmt: skip
    ctx.db.flush()
    return version


def set_state(ctx: Context, order: Order, goal: OrderState) -> None:
    """Only allowed steps are possible, and each one is written into the history."""
    if not may_become(order.state, goal):
        raise AppError(409, "wrong_step", f"This order is {STATE_WORDS[order.state].lower()}. It cannot become {STATE_WORDS[goal].lower()}.")
    ctx.record("order", order.id, "step", STATE_WORDS[order.state], STATE_WORDS[goal])
    order.state = goal
    order.revision += 1


def check_revision(ctx: Context, order: Order, seen: int) -> None:
    """Somebody else has saved this order in the meantime. Nothing is overwritten: the second person sees what is new."""
    if order.revision == seen:
        return
    recent = select(Activity).where(Activity.subject == "order", Activity.subject_id == order.id).order_by(Activity.id.desc()).limit(5)
    news = [{"actor": row.actor, "action": row.action, "old": row.old, "new": row.new, "at": row.at.isoformat()} for row in ctx.db.scalars(recent)]
    message = "Somebody has changed this order while you had it open. Look at the changes, then decide."
    raise AppError(409, "changed_meanwhile", message, news=news, revision=order.revision)


# The same day in a query
DUE_DAY = Order.delivery_day - Order.terms["balance_due_days"].as_integer()


def due_day(order: Order) -> date:
    """When the rest has to be paid, as it was agreed for this order."""
    return balance_due_on(order.delivery_day, order.terms["balance_due_days"])


def agreed_with(order: Order, version: OrderVersion) -> dict[str, Any]:
    """Prices, rules and terms that a changed drawing keeps."""
    return version.price | {"terms": order.terms}


@dataclass(frozen=True, slots=True)
class CountChange:
    code: str
    name: str
    old: int
    new: int


@dataclass(frozen=True, slots=True)
class Difference:
    """What a new drawing would change in an order."""

    items: list[CountChange]
    old_total: Decimal
    new_total: Decimal
    missing: list[Shortage]
    quote: Quote

    @property
    def more(self) -> Decimal:
        return self.new_total - self.old_total


def count_changes(old: Mapping[str, int], new: Mapping[str, int], names: Mapping[str, str]) -> list[CountChange]:
    codes = [code for code in {**old, **new} if old.get(code, 0) != new.get(code, 0)]
    return [CountChange(code, names.get(code, code), old.get(code, 0), new.get(code, 0)) for code in codes]


def difference(ctx: Context, order: Order, document: PlanDocument, discount: Decimal | None = None) -> Difference:
    """Compares before anything is saved. The old pieces keep their old prices, only new kinds of pieces take the price of today."""
    current = version_of(ctx, order)
    quote = quote_for(ctx, document, order.discount_percent if discount is None else discount, agreed=agreed_with(order, current))
    before = {line.code: line.quantity for line in lines_of(ctx, order) if line.kind == "item"}
    return Difference(
        items=count_changes(before, quote.counts, load_catalog(ctx).names),
        old_total=current.total,
        new_total=quote.total,
        missing=shortages(ctx, quote.uses, uses_of(ctx, order.id), document.answers.event_date),
        quote=quote,
    )


STOCK_STATE = {OrderState.HELD: ReservationState.HELD, OrderState.BOOKED: ReservationState.BOOKED}
CHANGEABLE = (OrderState.QUOTE, OrderState.HELD, OrderState.BOOKED)


def change_order(ctx: Context, order: Order, document: PlanDocument, reason: str, discount: Decimal | None = None, keep_old: bool = True) -> Difference:
    """Saves a new version: stock, price and ledger change together or not at all. The caller has locked the order.

    `keep_old` is False while a customer is still booking. Nothing was agreed yet, so the version is written again.
    """
    if order.state not in CHANGEABLE:
        raise AppError(409, "too_late", f"This order is {STATE_WORDS[order.state].lower()}. Its plan cannot change any more.")
    change = difference(ctx, order, document, discount)
    if order.state in STOCK_STATE:
        missing = reserve(ctx, order, change.quote.uses, STOCK_STATE[order.state], document.answers.event_date)
        if missing:
            raise NotFree(missing, document.answers.event_date)
    old_day, answers = order.event_date, document.answers
    # A signed version stays as it was signed, also while the customer is still booking.
    if keep_old or ctx.db.scalar(select(Contract.id).where(Contract.order_id == order.id, Contract.version == order.version)):
        order.version += 1
    else:
        ctx.db.execute(delete(OrderLine).where(OrderLine.order_id == order.id, OrderLine.version == order.version))
        ctx.db.execute(delete(OrderVersion).where(OrderVersion.order_id == order.id, OrderVersion.number == order.version))
    order.revision += 1
    order.guests, order.event_date, order.event_kind = answers.guests, answers.event_date, answers.kind
    order.delivery_day, order.pickup_day = change.quote.delivery_day, change.quote.pickup_day
    order.zone_id, order.zip = change.quote.zone.id if change.quote.zone else None, answers.zip
    order.ground, order.options = answers.ground, answers.options.model_dump()
    if discount is not None:
        order.discount_percent = discount
    write_version(ctx, order, document, change.quote, reason)
    if order.state == OrderState.BOOKED:
        write_difference(ctx, order, change.more)
        plan_stops(ctx, order)
    ctx.record("order", order.id, "plan changed", dollars(change.old_total), f"{dollars(change.new_total)}, version {order.version}. {reason}")
    if old_day != order.event_date:
        ctx.record("order", order.id, "date changed", day_text(old_day, year=True), day_text(order.event_date, year=True))
    return change


def write_difference(ctx: Context, order: Order, more: Decimal) -> None:
    """A booked order becomes more expensive with an extra charge, or cheaper with a correction that names the first charge."""
    label, charge = f"Change of the plan, version {order.version}", first_charge(ctx, order.id)
    reference = f"charge:{order.id}:{order.version}"
    if more > 0:
        add_entry(ctx, order.id, EntryKind.CHARGE, more, label, reference)
    elif more < 0 and charge:
        add_entry(ctx, order.id, EntryKind.CORRECTION, more, label, reference, corrects=charge.id)


class NotFree(AppError):
    """Something is taken. Carries what is missing, so that the refusal can be remembered and other ways can be offered."""

    def __init__(self, missing: list[Shortage], event_date: date) -> None:
        super().__init__(409, "not_free", shortage_text(missing), shortages=[shortage_facts(shortage) for shortage in missing])
        self.missing = missing
        self.event_date = event_date


def shortage_facts(shortage: Shortage) -> dict[str, Any]:
    return {"code": shortage.code, "name": shortage.name, "wanted": shortage.wanted, "free": shortage.free, "day": shortage.day.isoformat()}


def shortage_text(missing: list[Shortage]) -> str:
    """One calm sentence for the first two items that are not free."""
    parts = []
    for shortage in missing[:2]:
        name = shortage.name[0].lower() + shortage.name[1:]
        if shortage.free:
            parts.append(f"Of the {name} only {shortage.free} of {shortage.wanted} are free on {day_text(shortage.day)}.")
        else:
            parts.append(f"The {name} is taken on {day_text(shortage.day)}.")
    if len(missing) > 2:
        parts.append(f"{len(missing) - 2} more {'item is' if len(missing) == 3 else 'items are'} short.")
    return " ".join(parts)
