"""What the company rents, where it drives, and how many pieces are free on a day."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, Numeric, PrimaryKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Text

from app.models.base import Base, CompanyRow, Now, Size, company, link, one_of


class ItemGroup(CompanyRow, Base):
    __tablename__ = "item_group"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "code"), UniqueConstraint("workspace_id", "slug"))
    code: Mapped[str]
    slug: Mapped[str]
    name: Mapped[str]
    summary: Mapped[str]
    position: Mapped[int]


class Item(CompanyRow, Base):
    __tablename__ = "item"
    __table_args__ = (
        company(),
        link("group_id", "item_group"),
        link("picture_id", "stored_file"),
        UniqueConstraint("workspace_id", "code"),
        UniqueConstraint("workspace_id", "slug"),
        CheckConstraint("price >= 0 AND setup_price >= 0 AND replace_price >= 0", name="prices"),
        CheckConstraint("owned >= 0 AND cleaning_days >= 0 AND setup_minutes >= 0", name="numbers"),
        CheckConstraint("weight_lb >= 0 AND volume_cuft >= 0", name="load"),
    )
    group_id: Mapped[int]
    code: Mapped[str]
    slug: Mapped[str]
    name: Mapped[str]
    summary: Mapped[str]
    included: Mapped[str] = mapped_column(default="")
    size_text: Mapped[str] = mapped_column(default="")
    width_ft: Mapped[Size]
    depth_ft: Mapped[Size]
    height_ft: Mapped[Size]
    weight_lb: Mapped[Size]
    volume_cuft: Mapped[Size]
    price: Mapped[Decimal]
    # Tents, floors and stages are always set up by the crew. For other items setup is an option with this price.
    setup_included: Mapped[bool] = mapped_column(default=False)
    setup_price: Mapped[Decimal] = mapped_column(default=Decimal(0))
    setup_minutes: Mapped[Size]
    # What a new one costs. Suggested to the office when a piece does not come back.
    replace_price: Mapped[Decimal] = mapped_column(default=Decimal(0))
    cleaning_days: Mapped[int] = mapped_column(default=1)
    owned: Mapped[int]
    guests_per_piece: Mapped[Size | None]
    need_text: Mapped[str] = mapped_column(default="")
    # Items that can take its place, best one first.
    substitutes: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    # The paper model and drawing. See "How to add a new rental item" in the README.
    paper_model: Mapped[str]
    picture_id: Mapped[int | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    position: Mapped[int]


class StockChangeKind(StrEnum):
    OWNED = "owned"  # bought, sold or lost
    REPAIR = "repair"  # not usable for some days
    PARTNER = "partner"  # rented from a partner for some days


class StockChange(CompanyRow, Base):
    """Why the number of usable pieces changed."""

    __tablename__ = "stock_change"
    __table_args__ = (
        company(),
        link("item_id", "item"),
        link("member_id", "member"),
        one_of("kind", StockChangeKind),
        Index("ix_stock_change_item", "workspace_id", "item_id"),
    )
    item_id: Mapped[int]
    kind: Mapped[StockChangeKind]
    quantity: Mapped[int]
    first_day: Mapped[date | None]
    last_day: Mapped[date | None]
    reason: Mapped[str]
    member_id: Mapped[int | None]
    created_at: Mapped[Now]
    ended_at: Mapped[datetime | None]


class StockDay(Base):
    """One row per item and day, created when it is needed. The check makes the database refuse more than there is."""

    __tablename__ = "stock_day"
    __table_args__ = (
        PrimaryKeyConstraint("workspace_id", "item_id", "day"),
        company(),
        ForeignKeyConstraint(["workspace_id", "item_id"], ["item.workspace_id", "item.id"]),
        CheckConstraint("held >= 0 AND booked >= 0 AND repair >= 0 AND partner >= 0", name="no_negative"),
        CheckConstraint("held + booked + repair <= owned + partner", name="never_more_than_owned"),
    )
    workspace_id: Mapped[UUID]
    item_id: Mapped[int]
    day: Mapped[date]
    owned: Mapped[int]
    held: Mapped[int] = mapped_column(default=0, server_default="0")
    booked: Mapped[int] = mapped_column(default=0, server_default="0")
    repair: Mapped[int] = mapped_column(default=0, server_default="0")
    partner: Mapped[int] = mapped_column(default=0, server_default="0")


class Refusal(CompanyRow, Base):
    """A wish that had to be refused because something was not free. A hint what to buy next."""

    __tablename__ = "refusal"
    __table_args__ = (company(), link("item_id", "item"), Index("ix_refusal_item", "workspace_id", "item_id"))
    item_id: Mapped[int]
    wanted: Mapped[int]
    free: Mapped[int]
    event_date: Mapped[date]
    created_at: Mapped[datetime]


class Zone(CompanyRow, Base):
    """A town the trucks drive to, with its delivery price and the answers for the plan on its page."""

    __tablename__ = "zone"
    __table_args__ = (
        company(),
        UniqueConstraint("workspace_id", "code"),
        UniqueConstraint("workspace_id", "slug"),
        CheckConstraint("price >= 0", name="price"),
    )
    # The code never changes. The slug is the address of the page, and the owner may rename it.
    code: Mapped[str]
    slug: Mapped[str]
    name: Mapped[str]
    zips: Mapped[list[str]] = mapped_column(ARRAY(Text))
    price: Mapped[Decimal]
    drive_minutes: Mapped[int]
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB)
    position: Mapped[int]


class DrivingTime(CompanyRow, Base):
    """Estimated minutes between two places. A place is the code of a zone or 'warehouse'."""

    __tablename__ = "driving_time"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "start", "goal"))
    start: Mapped[str]
    goal: Mapped[str]
    minutes: Mapped[int]


class PriceRule(CompanyRow, Base):
    """One number that takes part in every price, for example the sales tax."""

    __tablename__ = "price_rule"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "code"), CheckConstraint("value >= 0", name="value"))
    code: Mapped[str]
    label: Mapped[str]
    unit: Mapped[str]
    # Three decimals, because some towns have a sales tax like 8.875%.
    value: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    help: Mapped[str] = mapped_column(default="")
    position: Mapped[int]
