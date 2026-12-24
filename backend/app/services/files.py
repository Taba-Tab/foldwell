"""Stored files with their fingerprint and the people who may see them."""

import hashlib

from app.adapters.files import get_files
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
