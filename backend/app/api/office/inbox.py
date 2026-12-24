"""The inbox: messages from customers, their prepared drafts, and the answers of a person."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OfficeRead, OfficeWrite
from app.domain.reading.facts import Name
from app.models import Inquiry
from app.schemas.orders import FactIn, PasteIn, ReplyIn
from app.services import inbox
from app.services.context import Context
from app.services.drafts import ask_for_draft
from app.services.inbox_view import detail, listing

router = APIRouter(prefix="/inbox")


def message_out(ctx: Context, inquiry: Inquiry) -> dict[str, Any]:
    ctx.db.flush()
    return detail(ctx, inquiry)


@router.get("")
def list_messages(ctx: OfficeRead, tab: str = "new", page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict[str, Any]:
    return listing(ctx, tab, page)


@router.post("", status_code=201)
def paste_message(wish: PasteIn, ctx: OfficeWrite) -> dict[str, Any]:
    """An email that was copied out of a mail program. A draft is prepared in the background."""
    return message_out(ctx, inbox.paste(ctx, wish.text))


@router.get("/{inquiry_id}")
def read_message(inquiry_id: int, ctx: OfficeRead) -> dict[str, Any]:
    return detail(ctx, inbox.get_inquiry(ctx, inquiry_id))


@router.post("/{inquiry_id}/read")
def read_again(inquiry_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    """A new draft from the reader that is set up now. Corrections of the old one are not taken over."""
    inquiry = inbox.get_inquiry(ctx, inquiry_id, lock=True)
    ask_for_draft(ctx, inquiry)
    return message_out(ctx, inquiry)


@router.put("/{inquiry_id}/facts/{name}")
def correct_fact(inquiry_id: int, name: Name, wish: FactIn, ctx: OfficeWrite) -> dict[str, Any]:
    inquiry = inbox.get_inquiry(ctx, inquiry_id, lock=True)
    inbox.correct(ctx, inquiry, name, wish.value)
    return message_out(ctx, inquiry)


@router.post("/{inquiry_id}/reply")
def send_reply(inquiry_id: int, wish: ReplyIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Only the reply, without a quote."""
    inquiry = inbox.get_inquiry(ctx, inquiry_id, lock=True)
    inbox.send_reply(ctx, inquiry, wish.text, wish.name, wish.email)
    return message_out(ctx, inquiry)


@router.post("/{inquiry_id}/close")
def close_message(inquiry_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    inquiry = inbox.get_inquiry(ctx, inquiry_id, lock=True)
    inbox.close(ctx, inquiry)
    return message_out(ctx, inquiry)


@router.post("/{inquiry_id}/open")
def open_message_again(inquiry_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    inquiry = inbox.get_inquiry(ctx, inquiry_id, lock=True)
    inbox.open_again(ctx, inquiry)
    return message_out(ctx, inquiry)
