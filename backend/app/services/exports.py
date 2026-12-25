"""Lists for the owner's spreadsheet. Whoever takes data out of the app stands in the history with it."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.core.clock import local, local_day
from app.core.errors import not_found
from app.domain.orders import STATE_WORDS
from app.domain.planning.rules import KIND_NAMES, EventKind
from app.domain.sheets import write_sheet
from app.models import Customer, EntryKind, Item, LedgerEntry, Order, OrderVersion
from app.services import customers as people
from app.services import item_editor as editor
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.imports import COLUMNS
from app.services.ledger import NOTHING, money_of_many

type Table = tuple[list[str], list[list[Any]]]  # the names of the columns, and the rows


def catalog(ctx: Context) -> Table:
    """The same columns that an import reads, so prices can be changed in a spreadsheet and come back."""
    known = load_catalog(ctx)
    rows = []
    for item in ctx.db.scalars(select(Item).where(Item.is_active).order_by(Item.position)):
        values = editor.fields_of(known, item) | {"code": item.code, "group": known.group_of(item).name, "owned": item.owned}
        rows.append([values[column.key] for column in COLUMNS])
    return [column.label for column in COLUMNS], rows


def orders(ctx: Context) -> Table:
    """What was agreed stands beside what the ledger says. They differ after a cancellation or a damage."""
    found = (
        select(Order, Customer, OrderVersion.total).outerjoin(Customer, Customer.id == Order.customer_id)
        .join(OrderVersion, (OrderVersion.order_id == Order.id) & (OrderVersion.number == Order.version)).order_by(Order.number)
    )  # fmt: skip
    lines = ctx.db.execute(found).all()
    money = money_of_many(ctx, [line.Order.id for line in lines])
    head = ["Order", "Event", "Kind", "State", "Event day", "Delivery", "Pickup", "Guests", "Customer", "Company", "Email", "Phone", "Address", "ZIP"]
    rows = []
    for order, customer, total in lines:
        sums, person = money.get(order.id, NOTHING), customer or Customer(name="", company_name="", email="", phone="")
        rows.append([
            f"F-{order.number}", order.title, KIND_NAMES[EventKind(order.event_kind)], STATE_WORDS[order.state],
            order.event_date, order.delivery_day, order.pickup_day, order.guests,
            person.name, person.company_name, person.email, person.phone, order.address, order.zip,
            total, sums.charged, sums.paid_now, *_two_ways(sums.balance),
        ])  # fmt: skip
    return [*head, "Agreed price", "Charged", "Paid", "Open", "Paid too much"], rows


def payments(ctx: Context) -> Table:
    """The whole ledger, line by line. Every kind of money has its own column, so that a bookkeeper can add them up."""
    found = (
        select(LedgerEntry, Order.number, Customer.name, Customer.company_name).join(Order, Order.id == LedgerEntry.order_id)
        .outerjoin(Customer, Customer.id == Order.customer_id).order_by(LedgerEntry.created_at, LedgerEntry.id)
    )  # fmt: skip
    rows = []
    for entry, number, name, company in ctx.db.execute(found):
        came_in = entry.kind in (EntryKind.PAYMENT, EntryKind.REFUND)
        plus, minus = _two_ways(entry.amount)
        sums = ["", "", minus, plus] if came_in else [plus, minus, "", ""]
        at = local(entry.created_at)
        rows.append([at.date(), f"{at:%H:%M}", f"F-{number}", company or name or "", entry.label, *sums, entry.provider_ref if came_in else ""])
    return ["Day", "Time", "Order", "Customer", "What", "Charged", "Taken back", "Paid", "Paid back", "Reference"], rows


def customers(ctx: Context) -> Table:
    rows = [
        [
            row.Customer.name, row.Customer.company_name, row.Customer.email, row.Customer.phone, people.KINDS[row.Customer.kind],
            people.LANGUAGES[row.Customer.language], local_day(row.Customer.created_at), row.events, row.last,
            row.total, *_two_ways(row.open), row.Customer.note,
        ]
        for row in ctx.db.execute(people.with_money().order_by(Customer.name, Customer.id))
    ]  # fmt: skip
    head = ["Name", "Company", "Email", "Phone", "Kind", "Language", "Customer since", "Events", "Last event", "Charged", "Open", "Paid too much", "Note"]
    return head, rows


def _two_ways(amount: Decimal) -> tuple[Decimal | str, Decimal | str]:
    """No cell is negative: spreadsheets could read a minus at the start as a formula, and two columns are easier to add up."""
    return amount if amount > 0 else "", -amount if amount < 0 else ""


EXPORTS: dict[str, Callable[[Context], Table]] = {"catalog": catalog, "orders": orders, "payments": payments, "customers": customers}


def export(ctx: Context, name: str) -> bytes:
    if name not in EXPORTS:
        raise not_found("list")
    head, rows = EXPORTS[name](ctx)
    ctx.record("export", 0, f"{name} exported", "", f"{len(rows)} rows")
    return write_sheet(head, rows)
