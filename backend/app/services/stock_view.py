"""The stock as the office sees it: a timeline of items and days, and who uses what."""

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from app.core.errors import not_found
from app.models import Item, Member, StockChange, StockChangeKind
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.search import bare, words_of
from app.services.stock import stock_between
from app.services.stock_changes import lacking, losing_orders

TIGHT = 0.2  # A fifth or less of the pieces is left, or only the last one


def level(free: int, usable: int) -> str:
    """free, tight, full or short. The page shows a word and a mark for each of them, never only a color."""
    if free < 0:
        return "short"
    if free == 0:
        return "full"
    return "tight" if free <= usable * TIGHT or (free == 1 and usable > 1) else "free"


def timeline(ctx: Context, first: date, days: int, group: str = "", text: str = "") -> dict[str, Any]:
    """Items as rows, days as columns. Each cell holds what is free and how many are there at all."""
    catalog, dates = load_catalog(ctx), [first + timedelta(days=i) for i in range(days)]
    items = [item for item in catalog.items.values() if item.is_active and (not group or catalog.group_of(item).slug == group)]
    items = [item for item in items if all(word in bare(item.name) for word in words_of(text))]
    found = stock_between(ctx, [item.id for item in items], first, dates[-1])
    missing = {(lack.item_id, lack.day): lack.missing for lack in lacking(ctx)}
    rows = []
    for item in items:
        cells = []
        for day in dates:
            stock = found[(item.id, day)]
            free = -missing[(item.id, day)] if (item.id, day) in missing else stock.free
            usable = stock.owned + stock.partner - stock.repair
            cells.append({"free": free, "usable": usable, "used": usable - stock.free, "level": level(free, usable)})
        rows.append({"id": item.id, "code": item.code, "name": item.name, "group": catalog.group_of(item).name, "owned": item.owned, "cells": cells})
    return {
        "first": first.isoformat(),
        "days": [day.isoformat() for day in dates],
        "today": ctx.today.isoformat(),
        "groups": [{"slug": row.slug, "name": row.name} for row in catalog.groups.values()],
        "items": rows,
    }


def one_day(ctx: Context, item: Item, day: date) -> dict[str, Any]:
    """Behind one cell: where every piece is on this day."""
    stock = stock_between(ctx, [item.id], day, day)[(item.id, day)]
    lack = next((lack.missing for lack in lacking(ctx) if lack.item_id == item.id and lack.day == day), 0)
    return {
        "id": item.id, "code": item.code, "name": item.name, "day": day.isoformat(), "owned": item.owned, "partner": stock.partner, "repair": stock.repair,
        "held": stock.held, "booked": stock.booked, "free": -lack if lack else stock.free, "missing": lack, "cleaning_days": item.cleaning_days,
        "orders": losing_orders(ctx, item.id, [day]),
        "changes": changes_of(ctx, item.id),
    }  # fmt: skip


def item_by_code(ctx: Context, code: str) -> Item:
    item = load_catalog(ctx).items.get(code)
    if item is None:
        raise not_found("item")
    return item


def changes_of(ctx: Context, item_id: int) -> list[dict[str, Any]]:
    """Repairs, rented pieces and changed numbers, the newest first."""
    rows = (
        select(StockChange, Member.name)
        .outerjoin(Member, Member.id == StockChange.member_id)
        .where(StockChange.item_id == item_id)
        .order_by(StockChange.id.desc())
        .limit(30)
    )
    return [
        {
            "id": row.id, "kind": row.kind, "quantity": row.quantity, "first": row.first_day.isoformat() if row.first_day else None,
            "last": row.last_day.isoformat() if row.last_day else None, "reason": row.reason, "by": name or "", "at": row.created_at.isoformat(),
            "is_open": row.kind != StockChangeKind.OWNED and row.ended_at is None and row.last_day is not None and row.last_day >= ctx.today,
        }
        for row, name in ctx.db.execute(rows)
    ]  # fmt: skip


def lack_words(lacks: Iterable[Any]) -> str:
    """What the page says after a change that was saved with the decision "later"."""
    lacks = list(lacks)
    return f"Saved. {len(lacks)} {'day is' if len(lacks) == 1 else 'days are'} short now. They are on the list of today." if lacks else "Saved."
