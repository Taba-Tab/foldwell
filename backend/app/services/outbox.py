"""Every email that the company has written, exactly as it arrives."""

from datetime import datetime
from typing import Any

from sqlalchemy import select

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


def letter_facts(row: Email) -> dict[str, Any]:
    return {
        "id": row.id, "kind": row.kind, "to_name": row.to_name, "to_address": row.to_address, "subject": row.subject, "text": row.text_body,
        "html": row.html_body, "state": row.state, "at": row.created_at.isoformat(), "sent_at": row.sent_at.isoformat() if row.sent_at else None,
        "order_id": row.order_id,
    }  # fmt: skip
