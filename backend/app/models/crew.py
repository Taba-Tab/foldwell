"""Trucks, trips, stops and what the crew reports from the road."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CompanyRow, company, link, one_of


class Truck(CompanyRow, Base):
    __tablename__ = "truck"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "name"), CheckConstraint("volume_cuft > 0 AND weight_lb > 0", name="size"))
    name: Mapped[str]
    volume_cuft: Mapped[int]
    weight_lb: Mapped[int]
    # A truck that was sold stays in the days it has driven.
    is_active: Mapped[bool] = mapped_column(default=True)
    position: Mapped[int]


class Trip(CompanyRow, Base):
    """One truck on one day."""

    __tablename__ = "trip"
    __table_args__ = (company(), link("truck_id", "truck"), UniqueConstraint("workspace_id", "truck_id", "day"))
    truck_id: Mapped[int]
    day: Mapped[date]
    start_minute: Mapped[int] = mapped_column(default=420)


class TripCrew(CompanyRow, Base):
    __tablename__ = "trip_crew"
    __table_args__ = (company(), link("trip_id", "trip"), link("member_id", "member"), UniqueConstraint("workspace_id", "trip_id", "member_id"))
    trip_id: Mapped[int]
    member_id: Mapped[int]


class StopKind(StrEnum):
    DELIVERY = "delivery"
    PICKUP = "pickup"


class StopState(StrEnum):
    PLANNED = "planned"
    LOADED = "loaded"
    ON_THE_WAY = "on_the_way"
    ARRIVED = "arrived"
    WORK_DONE = "work_done"  # set up, or counted at the pickup
    DONE = "done"  # signed, or nobody was there
    CANCELLED = "cancelled"  # the row stays, so work that a phone reports later still finds its stop


class Stop(CompanyRow, Base):
    """A delivery or a pickup. It belongs to a trip as soon as the office has put it on a truck."""

    __tablename__ = "stop"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("trip_id", "trip"),
        one_of("kind", StopKind),
        one_of("state", StopState),
        UniqueConstraint("workspace_id", "order_id", "kind"),
        Index("ix_stop_day", "workspace_id", "day"),
        Index("ix_stop_trip", "workspace_id", "trip_id"),
    )
    order_id: Mapped[int]
    kind: Mapped[StopKind]
    day: Mapped[date]
    trip_id: Mapped[int | None]
    position: Mapped[int] = mapped_column(default=0)
    # Minutes after midnight in local time
    window_start: Mapped[int]
    window_end: Mapped[int]
    is_exact: Mapped[bool] = mapped_column(default=False)
    state: Mapped[StopState]
    # Which list the crew saw. The office raises it when plan, address or window change.
    revision: Mapped[int] = mapped_column(default=1)
    checked: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # Members who had this stop before the office moved it. Their phones may still report finished work.
    earlier_crew: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    signed_by: Mapped[str] = mapped_column(default="")
    signature: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    done_at: Mapped[datetime | None]


class CrewAction(CompanyRow, Base):
    """One thing the crew did, with the number the phone gave it. The same number is accepted once."""

    __tablename__ = "crew_action"
    __table_args__ = (
        company(),
        link("stop_id", "stop"),
        link("member_id", "member"),
        UniqueConstraint("workspace_id", "key", name="uq_crew_action_key"),
        Index("ix_crew_action_stop", "workspace_id", "stop_id"),
    )
    key: Mapped[UUID]
    stop_id: Mapped[int]
    member_id: Mapped[int]
    kind: Mapped[str]
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    happened_at: Mapped[datetime]
    received_at: Mapped[datetime]
    outcome: Mapped[str]


class Photo(CompanyRow, Base):
    __tablename__ = "photo"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("stop_id", "stop"),
        link("file_id", "stored_file"),
        UniqueConstraint("workspace_id", "key"),
        Index("ix_photo_order", "workspace_id", "order_id"),
    )
    key: Mapped[UUID]
    order_id: Mapped[int]
    stop_id: Mapped[int | None]
    file_id: Mapped[int]
    purpose: Mapped[str]
    caption: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime]


class OpenPoint(CompanyRow, Base):
    """Something that needs a person in the office."""

    __tablename__ = "open_point"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("stop_id", "stop"),
        link("solved_by", "member"),
        Index("ix_open_point_open", "workspace_id", "solved_at"),
    )
    order_id: Mapped[int | None]
    stop_id: Mapped[int | None]
    kind: Mapped[str]
    text: Mapped[str]
    created_at: Mapped[datetime]
    solved_at: Mapped[datetime | None]
    solved_by: Mapped[int | None]


class ReturnCount(CompanyRow, Base):
    """What came back to the warehouse, per item."""

    __tablename__ = "return_count"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("item_id", "item"),
        link("member_id", "member"),
        UniqueConstraint("workspace_id", "order_id", "item_id"),
        CheckConstraint("back >= 0 AND damaged >= 0 AND missing >= 0 AND back + missing = sent AND damaged <= back", name="adds_up"),
    )
    order_id: Mapped[int]
    item_id: Mapped[int]
    sent: Mapped[int]
    back: Mapped[int]
    damaged: Mapped[int] = mapped_column(default=0)
    missing: Mapped[int] = mapped_column(default=0)
    note: Mapped[str] = mapped_column(default="")
    member_id: Mapped[int | None]
    counted_at: Mapped[datetime]


class DamageState(StrEnum):
    FOUND = "found"  # counted in the warehouse, the office has not decided
    ASKED = "asked"  # shown to the customer with a price
    ANSWERED = "answered"  # the customer does not agree or has a question
    CHARGED = "charged"
    DROPPED = "dropped"


class Damage(CompanyRow, Base):
    """A damaged or missing piece. Nothing is charged before the office approves it."""

    __tablename__ = "damage"
    __table_args__ = (
        company(),
        link("order_id", "orders"),
        link("item_id", "item"),
        link("photo_id", "photo"),
        link("member_id", "member"),
        one_of("state", DamageState),
        CheckConstraint("quantity > 0 AND amount >= 0 AND repair_days >= 0", name="numbers"),
        Index("ix_damage_order", "workspace_id", "order_id"),
    )
    order_id: Mapped[int]
    item_id: Mapped[int]
    kind: Mapped[str]
    quantity: Mapped[int]
    text: Mapped[str] = mapped_column(default="")
    amount: Mapped[Decimal] = mapped_column(default=Decimal(0))
    repair_days: Mapped[int] = mapped_column(default=0)
    photo_id: Mapped[int | None]
    state: Mapped[DamageState]
    customer_note: Mapped[str] = mapped_column(default="")
    customer_agrees: Mapped[bool | None]
    asked_at: Mapped[datetime | None]
    member_id: Mapped[int | None]
    created_at: Mapped[datetime]
