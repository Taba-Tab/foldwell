"""Addresses of pages that the owner may rename. An old address keeps working and leads to the new one."""

import re
import unicodedata
from collections.abc import Collection

from sqlalchemy import delete, select, update

from app.core.errors import AppError
from app.models import EventIdea, GuideArticle, Item, ItemGroup, OldAddress, Zone
from app.services.context import Context

type Named = Item | ItemGroup | EventIdea | Zone | GuideArticle


def slug_of(text: str) -> str:
    """ "Tent 40 by 60 ft" becomes "tent-40-by-60-ft"."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:80].strip("-")


def free_slug(text: str, known: Collection[str]) -> str:
    """The address for a new page. When another one has it already, a number makes the difference."""
    slug = slug_of(text) or "page"
    return slug if slug not in known else next(other for number in range(2, 10_000) if (other := f"{slug[:74]}-{number}") not in known)


def path_of(ctx: Context, row: Named) -> str:
    match row:
        case Item():
            group = ctx.db.scalars(select(ItemGroup.slug).where(ItemGroup.id == row.group_id)).one()
            return f"/rentals/{group}/{row.slug}"
        case ItemGroup():
            return f"/rentals/{row.slug}"
        case EventIdea():
            return f"/event-ideas/{row.slug}"
        case Zone():
            return f"/areas/{row.slug}"
        case GuideArticle():
            return f"/questions/{row.slug}"


def rename(ctx: Context, row: Named, slug: str) -> str:
    """Gives a page a new address and returns it. Links in old emails and search results still arrive."""
    wanted = slug_of(slug)
    if len(wanted) < 2:
        raise AppError(422, "empty_address", "The address needs at least two letters.", {"address": "Use letters, numbers and hyphens."})
    if wanted == row.slug:
        return path_of(ctx, row)
    kind = type(row)
    if ctx.db.scalar(select(kind.id).where(kind.slug == wanted, kind.id != row.id)):
        raise AppError(409, "address_taken", "Another page already has this address.", {"address": "Please choose another one."})
    old = path_of(ctx, row)
    below = [path_of(ctx, item) for item in ctx.db.scalars(select(Item).where(Item.group_id == row.id))] if isinstance(row, ItemGroup) else []
    row.slug = wanted
    ctx.db.flush()
    new = path_of(ctx, row)
    for start in (old, *below):
        lead(ctx, start, new + start.removeprefix(old))
    return new


def lead(ctx: Context, start: str, goal: str) -> None:
    """From now on an address leads to another one. Older addresses jump to the newest one directly, and the new one is not old any more."""
    ctx.db.execute(update(OldAddress).where(OldAddress.goal == start).values(goal=goal))
    ctx.db.execute(delete(OldAddress).where(OldAddress.path.in_([start, goal])))
    ctx.db.add(OldAddress(workspace_id=ctx.workspace_id, path=start, goal=goal))
    ctx.db.flush()


def goal_of(ctx: Context, path: str) -> str | None:
    """Where an old address leads today."""
    return ctx.db.scalar(select(OldAddress.goal).where(OldAddress.path == path))
