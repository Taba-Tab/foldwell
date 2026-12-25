"""Companies, people, sessions and settings."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CompanyRow, Now, company, link, one_of


class WorkspaceKind(StrEnum):
    DEMO = "demo"  # the shared company that everybody can look at
    VISITOR = "visitor"  # the private copy of one visitor
    PROOF = "proof"  # a copy for one run on the proof page
    COMPANY = "company"  # a real company, when DEMO_MODE is off


class Workspace(Base):
    """One company or one copy of the demo company. Needed before the company is known, so without row security."""

    __tablename__ = "workspace"
    __table_args__ = (
        one_of("kind", WorkspaceKind),
        Index("uq_workspace_current", "is_current", unique=True, postgresql_where=text("is_current")),
        Index("ix_workspace_kind_ends_at", "kind", "ends_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[WorkspaceKind]
    is_current: Mapped[bool] = mapped_column(default=False)
    built_for: Mapped[date]
    created_at: Mapped[Now]
    ends_at: Mapped[datetime | None]
    visitor: Mapped[str] = mapped_column(default="")
    # Moves the clock of this company in seconds. Tests and proof runs use it to jump over a deadline.
    clock_shift: Mapped[int] = mapped_column(default=0)


class MemberRole(StrEnum):
    OWNER = "owner"
    OFFICE = "office"
    CREW = "crew"


class Member(CompanyRow, Base):
    """Someone who works for the company."""

    __tablename__ = "member"
    __table_args__ = (company(), one_of("role", MemberRole), UniqueConstraint("workspace_id", "email"))
    name: Mapped[str]
    email: Mapped[str]
    phone: Mapped[str] = mapped_column(default="")
    role: Mapped[MemberRole]
    password_hash: Mapped[str] = mapped_column(default="")
    is_active: Mapped[bool] = mapped_column(default=True)


class Customer(CompanyRow, Base):
    __tablename__ = "customer"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "email"), CheckConstraint("email = lower(email)", name="email_lower"))
    name: Mapped[str]
    company_name: Mapped[str] = mapped_column(default="")
    email: Mapped[str]
    phone: Mapped[str] = mapped_column(default="")
    kind: Mapped[str] = mapped_column(default="family")
    language: Mapped[str] = mapped_column(default="en")
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[Now]


class LoginSession(Base):
    """A browser. Only the hash of its cookie is stored. Read before the company is known, so without row security."""

    __tablename__ = "login_session"
    __table_args__ = (Index("ix_login_session_workspace_id", "workspace_id"),)
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspace.id", ondelete="CASCADE"))
    member_id: Mapped[int | None]
    customer_id: Mapped[int | None]
    # False as long as the customer has only typed an email address. As soon as somebody else books with the same
    # address, such a session loses the customer, because nobody knows who of them is the real one.
    is_proven: Mapped[bool] = mapped_column(default=True)
    # Bookings that were started in this browser and may be finished here without a sign-in.
    bookings: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    # The open step of the two-minute tour, or nothing
    tour: Mapped[int | None]
    csrf_token: Mapped[str]
    created_at: Mapped[Now]
    expires_at: Mapped[datetime]


class LinkPurpose(StrEnum):
    PORTAL = "portal"
    INVITE = "invite"


class SignInLink(Base):
    """A link sent by email, valid once and for a short time. Opened before the company is known, so without row security."""

    __tablename__ = "sign_in_link"
    __table_args__ = (one_of("purpose", LinkPurpose), Index("ix_sign_in_link_workspace_id", "workspace_id"))
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspace.id", ondelete="CASCADE"))
    purpose: Mapped[LinkPurpose]
    customer_id: Mapped[int | None]
    member_id: Mapped[int | None]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class Setting(CompanyRow, Base):
    """One value the owner can change. app/services/company_settings.py knows all of them, with their normal values."""

    __tablename__ = "setting"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "key"))
    key: Mapped[str]
    value: Mapped[Any] = mapped_column(JSONB)


class Counter(CompanyRow, Base):
    """Numbers without gaps for people, for example order numbers."""

    __tablename__ = "counter"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "name"))
    name: Mapped[str]
    value: Mapped[int]


class RequestKey(CompanyRow, Base):
    """The answer to an action that must not happen twice. The same key gets the same answer again."""

    __tablename__ = "request_key"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "action", "key"))
    action: Mapped[str]
    key: Mapped[str]
    answer: Mapped[dict[str, Any]]
    created_at: Mapped[Now]


class Activity(CompanyRow, Base):
    """Who changed what, with the old and the new value."""

    __tablename__ = "activity"
    __table_args__ = (
        company(),
        link("member_id", "member"),
        Index("ix_activity_subject", "workspace_id", "subject", "subject_id"),
        Index("ix_activity_at", "workspace_id", "at"),
    )
    at: Mapped[datetime]
    member_id: Mapped[int | None]
    actor: Mapped[str]
    subject: Mapped[str]
    subject_id: Mapped[int | None]
    action: Mapped[str]
    old: Mapped[str] = mapped_column(default="")
    new: Mapped[str] = mapped_column(default="")
