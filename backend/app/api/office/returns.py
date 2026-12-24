"""What came back: counting, damage, and the final invoice."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile

from app.api.deps import OfficeWrite, SavingOffice, limited
from app.api.office.orders import order_out
from app.core.settings import get_settings
from app.schemas.orders import CountsIn, DamageIn
from app.services import returns
from app.services.context import work_in
from app.services.orders import lock_order

router = APIRouter()


@router.post("/orders/{order_id}/counts")
def save_counts(order_id: int, wish: CountsIn, ctx: OfficeWrite) -> dict[str, Any]:
    order = lock_order(ctx, order_id)
    returns.save_counts(ctx, order, [returns.Counted(row.item_id, row.back, row.damaged, row.note) for row in wish.counts])
    return order_out(ctx, order)


@router.post("/orders/{order_id}/all-back")
def all_back(order_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    """One click for the usual case: everything is back and in order."""
    order = lock_order(ctx, order_id)
    returns.count_everything_back(ctx, order)
    return order_out(ctx, order)


@router.post("/orders/{order_id}/damages/{damage_id}")
def decide(order_id: int, damage_id: int, wish: DamageIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Show it to the customer, charge it after the answer, or drop it."""
    order = lock_order(ctx, order_id)
    damage = returns.lock_damage(ctx, order, damage_id)
    if wish.action == "ask":
        amount = damage.amount if wish.amount is None else wish.amount
        returns.ask_customer(ctx, order, damage, amount, wish.text, wish.repair_days, wish.decision)
    elif wish.action == "charge":
        returns.charge_damage(ctx, order, damage, wish.amount)
    else:
        returns.drop_damage(ctx, order, damage, wish.repair_days, wish.decision)
    return order_out(ctx, order)


@router.post("/returns/photos", dependencies=[limited("upload", lambda: get_settings().limit_uploads)])
def add_photo(
    browser: SavingOffice, file: Annotated[UploadFile, File()], key: Annotated[UUID, Form()], order_id: Annotated[int, Form()],
    damage_id: Annotated[int, Form()],
) -> dict[str, Any]:  # fmt: skip
    """A picture of a damaged piece. The customer sees it together with the price."""
    data = file.file.read()
    with work_in(browser.company, browser.actor) as ctx:
        order = lock_order(ctx, order_id)
        returns.damage_photo(ctx, order, returns.lock_damage(ctx, order, damage_id), key, data)
        return order_out(ctx, order)


@router.post("/orders/{order_id}/close")
def close(order_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    """The last step: everything is counted and decided, and the final invoice goes out."""
    order = lock_order(ctx, order_id)
    returns.close_order(ctx, order)
    return order_out(ctx, order)
