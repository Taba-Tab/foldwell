"""Actions that must not happen twice. The browser sends a key with them, and the same key gets the same answer again."""

from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select

from app.models import RequestKey
from app.services.context import Context


def once(ctx: Context, action: str, key: str, work: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Runs `work` for a new key only. Two requests with the same key wait for each other, so the second one finds the answer."""
    if not key:
        return work()
    ctx.db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"{ctx.workspace_id}:{action}:{key}", 0))))
    known: dict[str, Any] | None = ctx.db.scalar(select(RequestKey.answer).where(RequestKey.action == action, RequestKey.key == key))
    if known is not None:
        return known
    answer = work()
    ctx.db.add(RequestKey(workspace_id=ctx.workspace_id, action=action, key=key, answer=answer, created_at=ctx.now))
    ctx.db.flush()
    return answer
