"""Inquiries, the assistant, website texts, files, emails, imports and background jobs."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Computed, Index, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CompanyRow, Now, company, link, one_of


class InquiryState(StrEnum):
    NEW = "new"
    QUOTED = "quoted"
    ANSWERED = "answered"
    CLOSED = "closed"


class Inquiry(CompanyRow, Base):
    __tablename__ = "inquiry"
    __table_args__ = (company(), link("order_id", "orders"), one_of("state", InquiryState), Index("ix_inquiry_state", "workspace_id", "state", "received_at"))
    source: Mapped[str]
    name: Mapped[str]
    email: Mapped[str] = mapped_column(default="")
    phone: Mapped[str] = mapped_column(default="")
    subject: Mapped[str] = mapped_column(default="")
    body: Mapped[str]
    language: Mapped[str] = mapped_column(default="en")
    # Answers from the planner, when the visitor came from there.
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    state: Mapped[InquiryState]
    # "waiting" while a job reads the message, then "ready" or "failed". Empty when nobody has asked for a draft.
    draft_state: Mapped[str] = mapped_column(default="")
    order_id: Mapped[int | None]
    received_at: Mapped[datetime]
    answered_at: Mapped[datetime | None]
    # What was really sent, and by whom
    answer: Mapped[str] = mapped_column(default="")
    answered_by: Mapped[str] = mapped_column(default="")


class Draft(CompanyRow, Base):
    """What the assistant or the simple rules read out of a message, each value with the words that prove it."""

    __tablename__ = "draft"
    __table_args__ = (company(), link("inquiry_id", "inquiry"), Index("ix_draft_inquiry", "workspace_id", "inquiry_id"))
    inquiry_id: Mapped[int]
    provider: Mapped[str]
    label: Mapped[str]
    # {"guests": {"value": 120, "words": "about 120 people"}, ...}. Missing facts are simply not there.
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB)
    wishes: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    unknown_wishes: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    questions: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    thrown_away: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    reply: Mapped[str] = mapped_column(default="")
    corrections: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime]


class GuideArticle(CompanyRow, Base):
    """A short article of the company guide. It is the only source for answers on the help page."""

    __tablename__ = "guide_article"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "slug"), Index("ix_guide_article_search", "search", postgresql_using="gin"))
    slug: Mapped[str]
    topic: Mapped[str]
    title: Mapped[str]
    body: Mapped[str]
    # Other words that people use when they ask, for example "bbq". Nobody reads them, but they find the article.
    words: Mapped[str] = mapped_column(default="")
    position: Mapped[int]
    updated_at: Mapped[datetime]
    search: Mapped[Any] = mapped_column(
        TSVECTOR, Computed("setweight(to_tsvector('english', title || ' ' || words), 'A') || setweight(to_tsvector('english', body), 'B')", persisted=True)
    )


class Question(CompanyRow, Base):
    """A question from the help page and what happened with it."""

    __tablename__ = "question"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "code"), link("inquiry_id", "inquiry"), Index("ix_question_state", "workspace_id", "state"))
    # The answer has its own address, and nobody else can guess it
    code: Mapped[str]
    text: Mapped[str]
    # The slugs of the best articles at that moment
    articles: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    # Only from an assistant: [{"text": "Rain is fine.", "sources": ["rain"]}, ...]
    answer: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    # "waiting" while a job asks the assistant, then "answered" or "nothing". Without an assistant "articles". Or "own_order".
    state: Mapped[str]
    # The message to the office, when the visitor has passed the question on to a person
    inquiry_id: Mapped[int | None]
    created_at: Mapped[datetime]
    # When the owner has dealt with it: the guide knows the answer now, or it is no question for a guide
    settled_at: Mapped[datetime | None]


class AssistantCall(CompanyRow, Base):
    """One call to the AI provider with its size, price and duration."""

    __tablename__ = "assistant_call"
    __table_args__ = (company(), Index("ix_assistant_call_created_at", "workspace_id", "created_at"))
    purpose: Mapped[str]
    provider: Mapped[str]
    model: Mapped[str] = mapped_column(default="")
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 5), default=Decimal(0))
    milliseconds: Mapped[int] = mapped_column(default=0)
    outcome: Mapped[str]
    created_at: Mapped[datetime]


class PageText(CompanyRow, Base):
    """A text or picture of the website that the owner has changed. The original words are in app/data/website.py."""

    __tablename__ = "page_text"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "key"))
    # The page and the field, for example "home/headline"
    key: Mapped[str]
    # Empty until the first draft is published
    published: Mapped[str | None]
    draft: Mapped[str | None]


class PageTextVersion(CompanyRow, Base):
    __tablename__ = "page_text_version"
    __table_args__ = (
        company(),
        link("page_text_id", "page_text"),
        link("member_id", "member"),
        Index("ix_page_text_version_text", "workspace_id", "page_text_id"),
    )
    page_text_id: Mapped[int]
    value: Mapped[str]
    published_at: Mapped[datetime]
    member_id: Mapped[int | None]


class OldAddress(CompanyRow, Base):
    """After a page is renamed, its old address leads to the new one."""

    __tablename__ = "old_address"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "path"))
    path: Mapped[str]
    goal: Mapped[str]
    created_at: Mapped[Now]


class EventIdea(CompanyRow, Base):
    """A complete example plan with its own page. Its texts are website texts like all others."""

    __tablename__ = "event_idea"
    __table_args__ = (company(), UniqueConstraint("workspace_id", "code"), UniqueConstraint("workspace_id", "slug"))
    # The code never changes. The slug is the address of the page, and the owner may rename it.
    code: Mapped[str]
    slug: Mapped[str]
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB)
    position: Mapped[int]


class StoredFile(CompanyRow, Base):
    """A file in the private folder. Copies share the files of the demo company, only new files belong to a copy."""

    __tablename__ = "stored_file"
    __table_args__ = (company(), Index("ix_stored_file_order", "workspace_id", "order_id"))
    storage_key: Mapped[str]
    name: Mapped[str]
    content_type: Mapped[str]
    size: Mapped[int]
    sha256: Mapped[str]
    # Who may see it: "public" for website pictures, "customer" for the customer of the order, "office" for the team.
    audience: Mapped[str]
    order_id: Mapped[int | None]
    created_at: Mapped[datetime]


class EmailState(StrEnum):
    WAITING = "waiting"
    SENT = "sent"
    FAILED = "failed"


class Email(CompanyRow, Base):
    """Written in the same transaction as the change it reports, sent later by a job."""

    __tablename__ = "email"
    __table_args__ = (company(), link("order_id", "orders"), one_of("state", EmailState), Index("ix_email_created_at", "workspace_id", "created_at"))
    kind: Mapped[str]
    to_name: Mapped[str]
    to_address: Mapped[str]
    subject: Mapped[str]
    text_body: Mapped[str]
    html_body: Mapped[str]
    state: Mapped[EmailState]
    order_id: Mapped[int | None]
    created_at: Mapped[datetime]
    sent_at: Mapped[datetime | None]


class ImportBatch(CompanyRow, Base):
    __tablename__ = "import_batch"
    __table_args__ = (company(), link("member_id", "member"))
    file_name: Mapped[str]
    state: Mapped[str]
    columns: Mapped[list[Any]] = mapped_column(JSONB)
    mapping: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    member_id: Mapped[int | None]
    created_at: Mapped[datetime]
    done_at: Mapped[datetime | None]


class ImportRow(CompanyRow, Base):
    __tablename__ = "import_row"
    __table_args__ = (company(), link("batch_id", "import_batch"), Index("ix_import_row_batch", "workspace_id", "batch_id", "number"))
    batch_id: Mapped[int]
    number: Mapped[int]
    cells: Mapped[list[Any]] = mapped_column(JSONB)
    problems: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    action: Mapped[str] = mapped_column(default="")
    # What the item looked like before, so that the import can be undone.
    before: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    item_id: Mapped[int | None]


class JobState(StrEnum):
    WAITING = "waiting"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Job(Base):
    """Background work. The worker looks for it across all companies, so without row security."""

    __tablename__ = "job"
    __table_args__ = (
        one_of("state", JobState),
        Index("ix_job_waiting", "run_at", postgresql_where="state = 'waiting'"),
        Index("ix_job_workspace_id", "workspace_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[UUID | None]
    kind: Mapped[str]
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    state: Mapped[JobState] = mapped_column(default=JobState.WAITING)
    tries: Mapped[int] = mapped_column(default=0)
    run_at: Mapped[Now]
    created_at: Mapped[Now]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    last_error: Mapped[str] = mapped_column(default="")


class RateHit(Base):
    """One action of one visitor, for the limits per hour. The visitor is a keyed hash, never an address."""

    __tablename__ = "rate_hit"
    __table_args__ = (Index("ix_rate_hit_who", "action", "visitor", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    visitor: Mapped[str]
    action: Mapped[str]
    at: Mapped[Now]


class ErrorNote(Base):
    """An unexpected error with the number the visitor saw. It contains no personal data."""

    __tablename__ = "error_note"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    number: Mapped[str]
    at: Mapped[Now]
    method: Mapped[str]
    route: Mapped[str]
    kind: Mapped[str]


class SystemNote(Base):
    """Facts about the installation, for example the last backup and the checks done by hand."""

    __tablename__ = "system_note"
    __table_args__ = (CheckConstraint("key <> ''", name="key"),)
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[Now]


class ProofRun(Base):
    """A run on the proof page: which one, when, how long and with what result."""

    __tablename__ = "proof_run"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    scenario: Mapped[str]
    ok: Mapped[bool]
    milliseconds: Mapped[int]
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    day: Mapped[date]
    at: Mapped[Now]
