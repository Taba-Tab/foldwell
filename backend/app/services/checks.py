"""Compares numbers that must say the same: stock rows with orders, order lines with totals, and the ledger with payments.

The demo builder stops when something differs. The system page, the tests and the check after a restored backup use it too.
"""

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import ColumnElement, Text, func, select, text
from sqlalchemy import cast as sql_cast

from app.domain.prices import ZERO, dollars
from app.models import Damage, DamageState, EntryKind, LedgerEntry, Order, OrderLine, OrderState, OrderVersion, Payment, PaymentState, Refund
from app.services.context import Context

STOCK = text("""
    WITH wanted AS (
      SELECT r.item_id, day::date AS day, sum(r.quantity) FILTER (WHERE r.state = 'held') AS held, sum(r.quantity) FILTER (WHERE r.state = 'booked') AS booked
      FROM reservation r, generate_series(r.first_day, r.last_day, interval '1 day') AS day
      WHERE r.workspace_id = :company AND r.state <> 'released' GROUP BY 1, 2
    ), stored AS (SELECT item_id, day, held, booked FROM stock_day WHERE workspace_id = :company)
    SELECT item.code, COALESCE(stored.day, wanted.day) AS day, COALESCE(stored.held, 0) AS held, COALESCE(stored.booked, 0) AS booked,
      COALESCE(wanted.held, 0) AS wanted_held, COALESCE(wanted.booked, 0) AS wanted_booked
    FROM stored FULL JOIN wanted ON stored.item_id = wanted.item_id AND stored.day = wanted.day
    JOIN item ON item.workspace_id = :company AND item.id = COALESCE(stored.item_id, wanted.item_id)
    WHERE COALESCE(stored.held, 0) <> COALESCE(wanted.held, 0) OR COALESCE(stored.booked, 0) <> COALESCE(wanted.booked, 0)
    ORDER BY 2, 1
""")
LINES = text("""
    WITH agreed AS (
      SELECT o.number, l.item_id, sum(l.quantity) AS count FROM orders o
      JOIN order_line l ON l.workspace_id = o.workspace_id AND l.order_id = o.id AND l.version = o.version AND l.kind = 'item'
      WHERE o.workspace_id = :company AND o.state IN ('held', 'booked', 'delivered', 'picked_up', 'closed') GROUP BY 1, 2
    ), reserved AS (
      SELECT o.number, r.item_id, sum(r.quantity) AS count FROM reservation r
      JOIN orders o ON o.workspace_id = r.workspace_id AND o.id = r.order_id WHERE r.workspace_id = :company AND r.state <> 'released' GROUP BY 1, 2
    )
    SELECT COALESCE(agreed.number, reserved.number) AS number, item.code, COALESCE(agreed.count, 0) AS agreed, COALESCE(reserved.count, 0) AS reserved
    FROM agreed FULL JOIN reserved ON agreed.number = reserved.number AND agreed.item_id = reserved.item_id
    JOIN item ON item.workspace_id = :company AND item.id = COALESCE(agreed.item_id, reserved.item_id)
    WHERE COALESCE(agreed.count, 0) <> COALESCE(reserved.count, 0) ORDER BY 1, 2
""")
CHARGED = (OrderState.BOOKED, OrderState.DELIVERED, OrderState.PICKED_UP, OrderState.CLOSED)


def differences(ctx: Context) -> list[str]:
    """An empty list means that everything adds up."""
    return [*stock_differences(ctx), *line_differences(ctx), *money_differences(ctx)]


def stock_differences(ctx: Context) -> list[str]:
    """Every stock row against the orders of that day, and what every order has against its own list."""
    company = {"company": ctx.workspace_id}
    days = [
        f"{row.code} on {row.day}: {row.held} held and {row.booked} booked, but the orders say {row.wanted_held} and {row.wanted_booked}"
        for row in ctx.db.execute(STOCK, company)
    ]
    orders = [f"F-{row.number}, {row.code}: {row.agreed} on the plan, {row.reserved} reserved" for row in ctx.db.execute(LINES, company)]
    return days + orders


def line_differences(ctx: Context) -> list[str]:
    """The lines of every version, also of the old ones, add up to its total."""
    rows = (
        select(Order.number, OrderVersion.number.label("version"), OrderVersion.total, func.sum(OrderLine.amount).label("lines"))
        .join(OrderVersion, OrderVersion.order_id == Order.id)
        .join(OrderLine, (OrderLine.order_id == Order.id) & (OrderLine.version == OrderVersion.number))
        .group_by(Order.number, OrderVersion.number, OrderVersion.total)
        .having(func.sum(OrderLine.amount) != OrderVersion.total)
    )
    return [f"F-{row.number}, version {row.version}: lines {row.lines}, total {row.total}" for row in ctx.db.execute(rows)]


def money_differences(ctx: Context) -> list[str]:
    """What the ledger says about an order against its agreed price, its payments, refunds and damages."""
    ledger: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    part = func.split_part(func.coalesce(sql_cast(LedgerEntry.provider_ref, Text), ""), ":", 1)
    for order_id, kind, reference, amount in ctx.db.execute(
        select(LedgerEntry.order_id, LedgerEntry.kind, part, func.sum(LedgerEntry.amount)).group_by(LedgerEntry.order_id, LedgerEntry.kind, part)
    ):
        ledger[order_id][str(kind) if kind in (EntryKind.PAYMENT, EntryKind.REFUND) else reference] += amount
    paid = _sums(ctx, Payment, Payment.state == PaymentState.PAID)
    back = _sums(ctx, Refund, Refund.state == "done")
    damage = _sums(ctx, Damage, Damage.state == DamageState.CHARGED)
    totals = dict(ctx.db.execute(select(OrderVersion.order_id, OrderVersion.total).join(Order, _current())).all())
    wrong = []
    for order in ctx.db.scalars(select(Order).order_by(Order.number)):
        has, price = ledger[order.id], totals[order.id] if order.state in CHARGED else ZERO
        for name, says, wanted in (
            ("price", has["charge"] + has["cancel"], price),
            ("payments", -has["payment"], paid.get(order.id, ZERO)),
            ("refunds", has["refund"], back.get(order.id, ZERO)),
            ("damages", has["damage"], damage.get(order.id, ZERO)),
        ):
            if says != wanted:
                wrong.append(f"F-{order.number}, {name}: the ledger says {dollars(says)}, the order says {dollars(wanted)}")
    return wrong


def _current() -> ColumnElement[bool]:
    return (Order.id == OrderVersion.order_id) & (Order.version == OrderVersion.number)


def _sums(ctx: Context, table: type[Payment] | type[Refund] | type[Damage], where: ColumnElement[bool]) -> dict[int, Decimal]:
    rows = select(table.order_id, func.sum(table.amount)).where(where).group_by(table.order_id)
    return dict(ctx.db.execute(rows).all())
