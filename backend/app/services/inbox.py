"""Messages from customers and what the office makes out of them."""

from sqlalchemy import select

from app.core.errors import not_found
from app.models import Inquiry
from app.services.context import Context


def get_inquiry(ctx: Context, inquiry_id: int, lock: bool = False) -> Inquiry:
    found = select(Inquiry).where(Inquiry.id == inquiry_id)
    inquiry = ctx.db.scalar(found.with_for_update() if lock else found)
    if inquiry is None:
        raise not_found("message")
    return inquiry
