"""The timeline of the stock, and every change of the number of usable pieces."""

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OfficeRead, OfficeWrite
from app.schemas.orders import Decision, OwnedIn, StockChangeIn
from app.services import stock_changes as changes
from app.services import stock_view as view

router = APIRouter(prefix="/stock")


@router.get("")
def timeline(
    ctx: OfficeRead, first: date | None = None, days: Annotated[int, Query(ge=1, le=62)] = 21, group: str = "", text: Annotated[str, Query(max_length=60)] = ""
) -> dict[str, Any]:
    """Free, tight and full at a glance."""
    return view.timeline(ctx, first or ctx.today, days, group, text)


@router.get("/{code}/{day}")
def one_day(code: str, day: date, ctx: OfficeRead) -> dict[str, Any]:
    """Which orders use this item on this day, and why it is not free."""
    return view.one_day(ctx, view.item_by_code(ctx, code), day)


@router.post("/{code}/owned")
def set_owned(code: str, wish: OwnedIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Bought, sold or lost. Without a decision, a change that orders would feel is refused with the list of these orders."""
    return {"message": view.lack_words(changes.set_owned(ctx, view.item_by_code(ctx, code).id, wish.owned, wish.reason, wish.decision))}


@router.post("/{code}/changes")
def add_change(code: str, wish: StockChangeIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Pieces go to repair, or some more are rented from a partner."""
    item = view.item_by_code(ctx, code)
    if wish.kind == "partner":
        changes.add_partner_pieces(ctx, item.id, wish.quantity, wish.first, wish.last, wish.reason)
        return {"message": "Saved."}
    return {"message": view.lack_words(changes.send_to_repair(ctx, item.id, wish.quantity, wish.first, wish.last, wish.reason, wish.decision))}


@router.post("/changes/{change_id}/end")
def end_change(change_id: int, ctx: OfficeWrite, decision: Decision = "") -> dict[str, Any]:
    """A repair is finished earlier, or pieces of a partner go back earlier."""
    return {"message": view.lack_words(changes.end_change(ctx, change_id, decision))}
