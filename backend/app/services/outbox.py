"""Every email that the company has written, exactly as it arrives."""

from datetime import datetime
from typing import Any

from sqlalchemy import select

from app.core.errors import not_found
from app.models import Email
from app.services.context import Context

MOST = 100


def letters(ctx: Context, *, since: datetime | None = None, order_id: int | None = None, kind: str = "") -> list[dict[str, Any]]:
    """The newest first."""
    wanted = select(Email).order_by(Email.id.desc()).limit(MOST)
    if since:
        wanted = wanted.where(Email.created_at >= since)
    if order_id:
        wanted = wanted.where(Email.order_id == order_id)
    if kind:
        wanted = wanted.where(Email.kind == kind)
    return [letter_facts(row) for row in ctx.db.scalars(wanted)]


def letter_html(ctx: Context, letter_id: int, *, since: datetime | None = None) -> str:
    """The page of one email. It is shown inside of a frame, so its links open in the whole window."""
    row = ctx.db.get(Email, (ctx.workspace_id, letter_id))
    if row is None or (since and row.created_at < since):
        raise not_found("email")
    return row.html_body.replace("<head>", '<head><base target="_top">', 1)


def letter_facts(row: Email) -> dict[str, Any]:
    return {
        "id": row.id, "kind": row.kind, "to_name": row.to_name, "to_address": row.to_address, "subject": row.subject, "text": row.text_body,
        "state": row.state, "at": row.created_at.isoformat(), "sent_at": row.sent_at.isoformat() if row.sent_at else None,
        "order_id": row.order_id,
    }  # fmt: skip
