"""Every email of the company: whether it has left, and exactly how it looks."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.api.deps import OfficeRead, OfficeWrite
from app.api.files import show_letter
from app.services import outbox

router = APIRouter(prefix="/outbox")


@router.get("")
def list_letters(
    ctx: OfficeRead, text: Annotated[str, Query(max_length=100)] = "", kind: Annotated[str, Query(max_length=40)] = "",
    state: Annotated[str, Query(pattern="^(|waiting|sent|failed)$")] = "", page: Annotated[int, Query(ge=1, le=10_000)] = 1,
) -> dict[str, Any]:  # fmt: skip
    return outbox.listing(ctx, text, kind, state, page)


@router.get("/{letter_id}")
def one_letter(letter_id: int, ctx: OfficeRead) -> Response:
    """The email as a page of its own, for the frame in the outbox."""
    return show_letter(outbox.letter_html(ctx, letter_id, for_office=True))


@router.post("/{letter_id}/send")
def send_again(letter_id: int, ctx: OfficeWrite) -> dict[str, bool]:
    outbox.send_again(ctx, letter_id)
    return {"done": True}
