"""All money of all orders. Entries are only added, and what a customer owes is always their sum."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.domain.prices import ZERO
from app.models import EntryKind, LedgerEntry
from app.services.context import Context

SIGNS = {EntryKind.CHARGE: 1, EntryKind.REFUND: 1, EntryKind.FEE: 1, EntryKind.PAYMENT: -1}


@dataclass(frozen=True, slots=True)
class Money:
    """The money of one order in the words of the customer."""

    charged: Decimal
    paid: Decimal
    refunded: Decimal
    balance: Decimal

    @property
    def paid_now(self) -> Decimal:
        """What we hold at the moment: everything paid without what went back."""
        return self.paid - self.refunded


NOTHING = Money(ZERO, ZERO, ZERO, ZERO)


def add_entry(
    ctx: Context,
    order_id: int,
    kind: EntryKind,
    amount: Decimal,
    label: str,
    reference: str | None = None,
    payment_id: int | None = None,
    corrects: int | None = None,
) -> bool:
    """Adds one entry. With a reference that is already there nothing happens, and the answer is False.

    The amount is given without a sign, except for corrections, which can go both ways.
    """
    signed = amount if kind == EntryKind.CORRECTION else amount * SIGNS[kind]
    row = {
        "workspace_id": ctx.workspace_id, "order_id": order_id, "kind": kind, "amount": signed, "label": label, "provider_ref": reference,
        "payment_id": payment_id, "corrects_id": corrects, "member_id": ctx.actor.member_id, "created_at": ctx.now,
    }  # fmt: skip
    written = ctx.db.execute(insert(LedgerEntry).values(**row).on_conflict_do_nothing(constraint="uq_ledger_entry_provider_ref").returning(LedgerEntry.id))
    return written.scalar() is not None


def entries(ctx: Context, order_id: int) -> list[LedgerEntry]:
    """In the order of time. When a deposit books an order, both are written at the same moment, and the price comes first."""
    price_first = LedgerEntry.kind != EntryKind.CHARGE
    return list(ctx.db.scalars(select(LedgerEntry).where(LedgerEntry.order_id == order_id).order_by(LedgerEntry.created_at, price_first, LedgerEntry.id)))


def money_of(ctx: Context, order_id: int) -> Money:
    return money_of_many(ctx, [order_id]).get(order_id, Money(ZERO, ZERO, ZERO, ZERO))


def money_of_many(ctx: Context, order_ids: list[int]) -> dict[int, Money]:
    """Adds up the entries of several orders with one query."""
    total: dict[int, dict[str, Decimal]] = {}
    rows = select(LedgerEntry.order_id, LedgerEntry.kind, func.sum(LedgerEntry.amount)).where(LedgerEntry.order_id.in_(order_ids))
    for order_id, kind, amount in ctx.db.execute(rows.group_by(LedgerEntry.order_id, LedgerEntry.kind)):
        total.setdefault(order_id, {})[kind] = amount
    return {order_id: _money(kinds) for order_id, kinds in total.items()}


def _money(kinds: dict[str, Decimal]) -> Money:
    charged = sum((kinds.get(kind, ZERO) for kind in (EntryKind.CHARGE, EntryKind.FEE, EntryKind.CORRECTION)), ZERO)
    paid, refunded = -kinds.get(EntryKind.PAYMENT, ZERO), kinds.get(EntryKind.REFUND, ZERO)
    return Money(charged, paid, refunded, sum(kinds.values(), ZERO))


def first_charge(ctx: Context, order_id: int) -> LedgerEntry | None:
    """The entry that a later correction names."""
    charge = select(LedgerEntry).where(LedgerEntry.order_id == order_id, LedgerEntry.kind == EntryKind.CHARGE)
    return ctx.db.scalar(charge.order_by(LedgerEntry.id).limit(1))
