"""Items and groups. The office may look at everything, and the owner changes it."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OfficeRead, OwnerRead, OwnerWrite
from app.schemas.office import ActiveIn, GroupIn, ItemIn, NewItemIn, PictureIn
from app.services import item_editor as editor
from app.services.stock_view import item_by_code

router = APIRouter(prefix="/catalog")


@router.get("")
def items(ctx: OfficeRead, text: Annotated[str, Query(max_length=100)] = "", group: str = "", old: bool = False) -> dict[str, Any]:
    """The groups with their items, found by a word or a code. `old` adds those that we do not rent any more."""
    return editor.overview(ctx, text, group, old)


@router.put("/groups/{code}")
def change_group(code: str, form: GroupIn, ctx: OwnerWrite) -> dict[str, Any]:
    """Name, sentence and address of a group. The old address of its pages keeps working."""
    editor.change_group(ctx, code, form)
    return editor.overview(ctx)


@router.get("/choices")
def choices(ctx: OwnerRead) -> dict[str, Any]:
    """Groups, drawings and items to choose from."""
    return editor.choices(ctx)


@router.post("/items", status_code=201)
def add_item(form: NewItemIn, ctx: OwnerWrite) -> dict[str, Any]:
    """A new item is in the planner, on the website and in the stock at once."""
    return editor.detail(ctx, editor.add_item(ctx, form))


@router.get("/items/{code}")
def one_item(code: str, ctx: OfficeRead) -> dict[str, Any]:
    return editor.detail(ctx, item_by_code(ctx, code))


@router.put("/items/{code}")
def change_item(code: str, form: ItemIn, ctx: OwnerWrite) -> dict[str, Any]:
    """New prices count for new quotes. Existing orders keep what they have agreed."""
    item = editor.get_item(ctx, code)
    editor.change_item(ctx, item, form)
    return editor.detail(ctx, item)


@router.post("/items/{code}/active")
def set_active(code: str, wish: ActiveIn, ctx: OwnerWrite) -> dict[str, Any]:
    item = editor.get_item(ctx, code)
    editor.set_active(ctx, item, wish.is_active)
    return editor.detail(ctx, item)


@router.post("/items/{code}/picture")
def set_picture(code: str, wish: PictureIn, ctx: OwnerWrite) -> dict[str, Any]:
    """An uploaded picture, or the paper model again."""
    item = editor.get_item(ctx, code)
    editor.set_picture(ctx, item, wish.file_id)
    return editor.detail(ctx, item)


@router.delete("/items/{code}")
def delete_item(code: str, ctx: OwnerWrite) -> dict[str, Any]:
    """Only while no order has used it."""
    editor.delete_item(ctx, editor.get_item(ctx, code))
    return editor.overview(ctx)
