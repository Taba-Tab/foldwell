"""Stored files with their fingerprint and the people who may see them."""

import hashlib
from datetime import timedelta
from itertools import batched

from sqlalchemy import text

from app.adapters.files import get_files
from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.errors import not_found
from app.models import StoredFile
from app.services.context import Context

ENDINGS = {"application/pdf": ".pdf", "image/webp": ".webp", "image/jpeg": ".jpg", "image/png": ".png", "text/csv": ".csv"}


def fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def store(ctx: Context, data: bytes, name: str, content_type: str, audience: str, order_id: int | None = None) -> StoredFile:
    """Writes the file first. If the transaction fails, a file without a row stays behind, and the nightly job removes it."""
    row = StoredFile(
        workspace_id=ctx.workspace_id,
        storage_key=get_files().save(data, ENDINGS[content_type]),
        name=name,
        content_type=content_type,
        size=len(data),
        sha256=fingerprint(data),
        audience=audience,
        order_id=order_id,
        created_at=ctx.now,
    )
    ctx.db.add(row)
    ctx.db.flush()
    return row


def content(row: StoredFile | None) -> bytes:
    if row is None:
        raise not_found("file")
    try:
        return get_files().read(row.storage_key)
    except FileNotFoundError as error:
        raise not_found("file") from error


def delete_lost_files() -> int:
    """Files of ended demo copies and of requests that failed. A file of the last two days stays, because its row may still come."""
    files, deleted = get_files(), 0
    for keys in batched(files.older_than(utc_now() - timedelta(days=2)), 500, strict=False):
        with open_session(Role.APP) as db:
            lost = list(db.scalars(text("SELECT files_without_owner(:keys)"), {"keys": list(keys)}))
        for key in lost:
            files.delete(key)
        deleted += len(lost)
    return deleted
