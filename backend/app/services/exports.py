"""Lists for the owner's spreadsheet. Whoever takes data out of the app stands in the history with it."""

from collections.abc import Callable
from typing import Any

from sqlalchemy import select

from app.core.errors import not_found
from app.domain.sheets import write_sheet
from app.models import Item
from app.services import item_editor as editor
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.imports import COLUMNS


def catalog(ctx: Context) -> tuple[list[str], list[list[Any]]]:
    """The same columns that an import reads, so prices can be changed in a spreadsheet and come back."""
    known = load_catalog(ctx)
    rows = []
    for item in ctx.db.scalars(select(Item).where(Item.is_active).order_by(Item.position)):
        values = editor.fields_of(known, item) | {"code": item.code, "group": known.group_of(item).name, "owned": item.owned}
        rows.append([values[column.key] for column in COLUMNS])
    return [column.label for column in COLUMNS], rows


EXPORTS: dict[str, Callable[[Context], tuple[list[str], list[list[Any]]]]] = {"catalog": catalog}


def export(ctx: Context, name: str) -> bytes:
    if name not in EXPORTS:
        raise not_found("list")
    head, rows = EXPORTS[name](ctx)
    ctx.record("export", 0, f"{name} exported", "", f"{len(rows)} rows")
    return write_sheet(head, rows)
