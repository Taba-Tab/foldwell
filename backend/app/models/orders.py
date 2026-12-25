"""Plans, orders, reservations and contracts."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Index, Numeric, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CompanyRow, Now, company, link, one_of


class Plan(CompanyRow, Base):
    """A saved drawing. The code is part of its link and cannot be guessed."""

    __tablename__ = "plan"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "code"), Index("ix_plan_code", "code"))
    code: Mapped[str]
    name: Mapped[str]
    # One checked JSON document: {"answers": {...}, "pieces": [...]}. Its shape is app.schemas.plans.PlanDocument.
    document: Mapped[dict[str, Any]] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[Now]
    updated_at: Mapped[Now]


class OrderState(StrEnum):
    QUOTE = "quote"
    HELD = "held"
    BOOKED = "booked"
    DELIVERED = "delivered"
    PICKED_UP = "picked_up"
    CLOSED = "closed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class Order(CompanyRow, Base):
    __tablename__ = "orders"
    __table_args__ = (
        company(),
        link("customer_id", "customer"),
        link("plan_id", "plan"),
        link("zone_id", "zone"),
        one_of("state", OrderState),
        UniqueConstraint("workspace_id", "number"),
        UniqueConstraint("workspace_id", "code"),
        # A second click on "Book this plan" finds the first order instead of making another one.
        Index("uq_orders_one_open_per_plan", "workspace_id", "plan_id", unique=True, postgresql_where=text("state IN ('quote', 'held')")),
        Index("ix_orders_state_event_date", "workspace_id", "state", "event_date"),
        Index("ix_orders_customer_id", "workspace_id", "customer_id"),
        CheckConstraint("delivery_day <= event_date AND event_date <= pickup_day", name="days_in_order"),
        CheckConstraint("discount_percent BETWEEN 0 AND 100", name="discount"),
    )
    number: Mapped[int]
    # Part of the link to the booking pages, so a booking can be finished before the first sign-in.
    code: Mapped[str]
    state: Mapped[OrderState]
    source: Mapped[str] = mapped_column(default="website")
    title: Mapped[str]
    event_kind: Mapped[str]
    guests: Mapped[int]
    event_date: Mapped[date]
    delivery_day: Mapped[date]
    pickup_day: Mapped[date]
    customer_id: Mapped[int | None]
    plan_id: Mapped[int | None]
    zone_id: Mapped[int | None]
    zip: Mapped[str] = mapped_column(default="")
    # Name, phone and company as they were typed for this event, when our record of the customer says something else.
    contact: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    address: Mapped[str] = mapped_column(default="")
    ground: Mapped[str] = mapped_column(default="grass")
    # Answers for the crew: gate width, slope, power, parking, notes.
    place: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Options that cost extra: waiver, exact window, late pickup, furniture setup.
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Deposit, due day and cancellation as they were when the order was made. The settings may change, a promise may not.
    terms: Mapped[dict[str, Any]] = mapped_column(JSONB)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0))
    discount_reason: Mapped[str] = mapped_column(default="")
    version: Mapped[int] = mapped_column(default=1)
    # Goes up with every change. Someone who saves with an old number is shown the newer state first.
    revision: Mapped[int] = mapped_column(default=1)
    # Why the order needs a person, for example "paid_too_late". Empty when everything is fine.
    needs_person: Mapped[str] = mapped_column(default="")
    quote_ends_on: Mapped[date | None]
    created_at: Mapped[datetime]
    booked_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]


class OrderVersion(CompanyRow, Base):
    """What was agreed at one point: the drawing and the price, both frozen."""

    __tablename__ = "order_version"
    __table_args__ = (company(), link("order_id", "orders"), link("member_id", "member"), UniqueConstraint("workspace_id", "order_id", "number"))
    order_id: Mapped[int]
    number: Mapped[int]
    document: Mapped[dict[str, Any]] = mapped_column(JSONB)
    price: Mapped[dict[str, Any]] = mapped_column(JSONB)
    total: Mapped[Decimal]
    reason: Mapped[str] = mapped_column(default="")
    member_id: Mapped[int | None]
    created_at: Mapped[datetime]


class OrderLine(CompanyRow, Base):
    """One line of a version, with its own copy of name and price. A new price list never changes it."""

    __tablename__ = "order_line"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("item_id", "item"),
        Index("ix_order_line_order", "workspace_id", "order_id", "version"),
        Index("ix_order_line_item", "workspace_id", "item_id"),
    )
    order_id: Mapped[int]
    version: Mapped[int]
    position: Mapped[int]
    kind: Mapped[str]
    item_id: Mapped[int | None]
    code: Mapped[str]
    name: Mapped[str]
    quantity: Mapped[int]
    unit_price: Mapped[Decimal]
    amount: Mapped[Decimal]
    rule: Mapped[str] = mapped_column(default="")


class ReservationState(StrEnum):
    HELD = "held"
    BOOKED = "booked"
    RELEASED = "released"


class Reservation(CompanyRow, Base):
    """Which order uses how many pieces from which day to which day, cleaning included."""

    __tablename__ = "reservation"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("item_id", "item"),
        one_of("state", ReservationState),
        CheckConstraint("quantity > 0 AND first_day <= last_day", name="sensible"),
        Index("ix_reservation_item_days", "workspace_id", "item_id", "first_day", "last_day"),
        Index("ix_reservation_order", "workspace_id", "order_id"),
    )
    order_id: Mapped[int]
    item_id: Mapped[int]
    quantity: Mapped[int]
    first_day: Mapped[date]
    last_day: Mapped[date]
    state: Mapped[ReservationState]


class HoldKind(StrEnum):
    CHECKOUT = "checkout"
    OFFICE = "office"


class Hold(CompanyRow, Base):
    """Until when the items of an order wait for a decision."""

    __tablename__ = "hold"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("member_id", "member"),
        one_of("kind", HoldKind),
        Index("uq_hold_one_open", "workspace_id", "order_id", unique=True, postgresql_where=text("ended_at IS NULL")),
        Index("ix_hold_open_until", "workspace_id", "until", postgresql_where=text("ended_at IS NULL")),
    )
    order_id: Mapped[int]
    kind: Mapped[HoldKind]
    until: Mapped[datetime]
    reason: Mapped[str] = mapped_column(default="")
    member_id: Mapped[int | None]
    created_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    ended_by: Mapped[str] = mapped_column(default="")


class ChangeRequest(CompanyRow, Base):
    """A changed drawing that the customer sends. The office decides."""

    __tablename__ = "change_request"
    __table_args__ = (company(), link("order_id", "orders"), link("member_id", "member"), Index("ix_change_request_order", "workspace_id", "order_id"))
    order_id: Mapped[int]
    document: Mapped[dict[str, Any]] = mapped_column(JSONB)
    note: Mapped[str] = mapped_column(default="")
    state: Mapped[str] = mapped_column(default="open")
    old_total: Mapped[Decimal]
    new_total: Mapped[Decimal]
    answer: Mapped[str] = mapped_column(default="")
    member_id: Mapped[int | None]
    created_at: Mapped[datetime]
    answered_at: Mapped[datetime | None]


class Contract(CompanyRow, Base):
    """The signed PDF with its fingerprint, so that a later change would be visible."""

    __tablename__ = "contract"
    __table_args__ = (company(), link("order_id", "orders"), link("file_id", "stored_file"), UniqueConstraint("workspace_id", "order_id", "version"))
    order_id: Mapped[int]
    version: Mapped[int]
    file_id: Mapped[int]
    fingerprint: Mapped[str]
    signer: Mapped[str]
    # The drawn signature as lines of points, or empty when only the name was typed.
    signature: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    signed_at: Mapped[datetime]


class ThreadMessage(CompanyRow, Base):
    """The conversation between customer and office about one order."""

    __tablename__ = "thread_message"
    __table_args__ = (company(), link("order_id", "orders"), link("member_id", "member"), Index("ix_thread_message_order", "workspace_id", "order_id"))
    order_id: Mapped[int]
    author: Mapped[str]
    member_id: Mapped[int | None]
    text: Mapped[str]
    created_at: Mapped[datetime]
    seen_at: Mapped[datetime | None]
