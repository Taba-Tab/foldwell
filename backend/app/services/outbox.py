"""Every email that the company has written, exactly as it arrives."""

from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from app.core.errors import AppError, not_found
from app.core.settings import get_settings
from app.jobs.queue import enqueue, try_again
from app.models import Email, EmailState, Job, JobState
from app.services.context import Context
from app.services.emails import PRIVATE
from app.services.search import fits

MOST = 100
PAGE = 40
NEWEST = (Email.created_at.desc(), Email.id.desc())
KINDS = {
    "quote": "Quotes", "confirmation": "Confirmations", "receipt": "Receipts", "reminder": "Reminders", "on_the_way": "Truck on the way",
    "change_answer": "Answers to changes", "message": "Messages", "reply": "Answers from the inbox", "damage": "Damages", "thank_you": "Thank you",
    "cancelled": "Cancellations", "refund": "Refunds", "paid_too_late": "Paid too late", "to_sign": "To sign", "sign_in": "Sign-in links",
    "invitation": "Invitations",
}  # fmt: skip


def listing(ctx: Context, text: str = "", kind: str = "", state: str = "", page: int = 1) -> dict[str, Any]:
    """For the office. The newest first."""
    wanted = select(Email).where(*fits(text, Email.to_name, Email.to_address, Email.subject))
    if kind:
        wanted = wanted.where(Email.kind == kind)
    if state:
        wanted = wanted.where(Email.state == state)
    count = ctx.db.scalar(select(func.count()).select_from(wanted.subquery())) or 0
    rows = ctx.db.scalars(wanted.order_by(*NEWEST).limit(PAGE).offset((page - 1) * PAGE))
    used = set(ctx.db.scalars(select(Email.kind).distinct()))
    return {
        "count": count, "page": page, "pages": max(1, -(-count // PAGE)), "letters": [letter_facts(row, for_office=True) for row in rows],
        "kinds": [[key, name] for key, name in KINDS.items() if key in used],
        "failed": ctx.db.scalar(select(func.count()).select_from(Email).where(Email.state == EmailState.FAILED)),
        "really_sends": get_settings().email_provider != "outbox",
    }  # fmt: skip


def letters(ctx: Context, *, since: datetime | None = None) -> list[dict[str, Any]]:
    """For the mailbox of the demo, where one visitor plays all roles. The newest first."""
    wanted = select(Email).order_by(*NEWEST).limit(MOST)
    return [letter_facts(row) for row in ctx.db.scalars(wanted.where(Email.created_at >= since) if since else wanted)]


def letter_html(ctx: Context, letter_id: int, *, since: datetime | None = None, for_office: bool = False) -> str:
    """The page of one email. It is shown inside of a frame, so its links open in the whole window."""
    row = ctx.db.get(Email, (ctx.workspace_id, letter_id))
    if row is None or (since and row.created_at < since) or (for_office and row.kind in PRIVATE):
        raise not_found("email")
    return row.html_body.replace("<head>", '<head><base target="_top">', 1)


def letter_facts(row: Email, for_office: bool = False) -> dict[str, Any]:
    """With the link of a sign-in email, a clerk could open the account of a customer or of the owner. So the office only sees that it exists."""
    is_private = for_office and row.kind in PRIVATE
    return {
        "id": row.id, "kind": row.kind, "to_name": row.to_name, "to_address": row.to_address, "subject": row.subject,
        "text": "" if is_private else row.text_body, "is_private": is_private, "state": row.state, "at": row.created_at.isoformat(),
        "sent_at": row.sent_at.isoformat() if row.sent_at else None, "order_id": row.order_id,
    }  # fmt: skip


def send_again(ctx: Context, letter_id: int) -> None:
    """The job that has given up starts once more. When it was cleaned away meanwhile, a new one does the work."""
    row = ctx.db.scalar(select(Email).where(Email.id == letter_id).with_for_update())
    if row is None:
        raise not_found("email")
    if row.state != EmailState.FAILED:
        raise AppError(409, "not_failed", "This email is on its way already.")
    row.state = EmailState.WAITING
    ctx.record("email", row.id, "sent again", "", row.subject)
    mine = (Job.workspace_id == ctx.workspace_id, Job.kind == "send_email", Job.state == JobState.FAILED, Job.data["email_id"].as_integer() == row.id)
    job_id = ctx.db.scalar(select(Job.id).where(*mine).order_by(Job.id.desc()).limit(1))
    if job_id is None or not try_again(ctx.db, job_id):
        enqueue(ctx.db, "send_email", ctx.workspace_id, email_id=row.id)
