"""Money. Everything a customer owes is the sum of ledger entries, never a number of its own."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CompanyRow, Now, company, link, one_of


class EntryKind(StrEnum):
    CHARGE = "charge"  # the price of an order, plus
    PAYMENT = "payment"  # money from the customer, minus
    REFUND = "refund"  # money back to the customer, plus
    FEE = "fee"  # damage or cancellation, plus
    CORRECTION = "correction"  # corrects an earlier entry that it names, plus or minus


class LedgerEntry(CompanyRow, Base):
    """Entries are only added. The app has no right to change them, and a trigger refuses it as well."""

    __tablename__ = "ledger_entry"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("payment_id", "payment"),
        link("corrects_id", "ledger_entry"),
        link("member_id", "member"),
        one_of("kind", EntryKind),
        # The same payment message can arrive many times. Its reference is accepted once.
        UniqueConstraint("workspace_id", "provider_ref", name="uq_ledger_entry_provider_ref"),
        CheckConstraint("amount <> 0", name="amount_not_zero"),
        CheckConstraint("(kind IN ('charge', 'refund', 'fee') AND amount > 0) OR (kind = 'payment' AND amount < 0) OR kind = 'correction'", name="sign"),
        CheckConstraint("kind <> 'correction' OR corrects_id IS NOT NULL", name="correction_names_entry"),
        Index("ix_ledger_entry_order", "workspace_id", "order_id"),
        Index("ix_ledger_entry_created_at", "workspace_id", "created_at"),
    )
    order_id: Mapped[int]
    kind: Mapped[EntryKind]
    amount: Mapped[Decimal]
    label: Mapped[str]
    provider_ref: Mapped[str | None]
    payment_id: Mapped[int | None]
    corrects_id: Mapped[int | None]
    member_id: Mapped[int | None]
    created_at: Mapped[datetime]


class PaymentState(StrEnum):
    OPEN = "open"
    PAID = "paid"
    DECLINED = "declined"
    EXPIRED = "expired"


class Payment(CompanyRow, Base):
    """One visit to the payment page. Its state is only a summary of the messages that arrived."""

    __tablename__ = "payment"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        one_of("state", PaymentState),
        UniqueConstraint("workspace_id", "provider", "reference"),
        Index("ix_payment_order", "workspace_id", "order_id"),
        Index("uq_payment_one_open", "workspace_id", "order_id", unique=True, postgresql_where="state = 'open'"),
        CheckConstraint("amount > 0", name="amount"),
    )
    order_id: Mapped[int]
    purpose: Mapped[str]
    amount: Mapped[Decimal]
    provider: Mapped[str]
    # The id of the payment page at the provider, cs_test_... in both versions. Empty until the provider has answered.
    reference: Mapped[str | None]
    # The id of the money movement at the provider, needed for a refund.
    intent: Mapped[str] = mapped_column(default="")
    url: Mapped[str] = mapped_column(default="")
    state: Mapped[PaymentState]
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    settled_at: Mapped[datetime | None]


class Refund(CompanyRow, Base):
    """A wish to send money back. The ledger entry is written when the provider confirms it."""

    __tablename__ = "refund"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("payment_id", "payment"),
        link("member_id", "member"),
        CheckConstraint("amount > 0", name="amount"),
        Index("ix_refund_order", "workspace_id", "order_id"),
    )
    order_id: Mapped[int]
    payment_id: Mapped[int]
    amount: Mapped[Decimal]
    reason: Mapped[str]
    reference: Mapped[str] = mapped_column(default="")
    state: Mapped[str] = mapped_column(default="requested")
    member_id: Mapped[int | None]
    created_at: Mapped[datetime]


class PaymentMessage(Base):
    """A signed message from a payment provider, exactly as it arrived. Its company is only known after reading it."""

    __tablename__ = "payment_message"
    __table_args__ = (UniqueConstraint("provider", "event_id"), Index("ix_payment_message_payment", "workspace_id", "payment_id"))
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    provider: Mapped[str]
    event_id: Mapped[str]
    kind: Mapped[str]
    body: Mapped[str]
    workspace_id: Mapped[UUID | None]
    payment_id: Mapped[int | None]
    received_at: Mapped[Now]
    handled_at: Mapped[datetime | None]
    result: Mapped[str] = mapped_column(default="")


class SimulatorPage(Base):
    """A payment page of the simulator. It plays the part of the provider, so it knows nothing about our other tables."""

    __tablename__ = "simulator_page"
    reference: Mapped[str] = mapped_column(primary_key=True)
    request_key: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    amount_cents: Mapped[int]
    intent: Mapped[str]
    status: Mapped[str] = mapped_column(default="open")
    payment_status: Mapped[str] = mapped_column(default="unpaid")
    refunded_cents: Mapped[int] = mapped_column(default=0)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    success_url: Mapped[str]
    cancel_url: Mapped[str]
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
