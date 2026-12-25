"""The owner changes the catalog: prices, sizes, texts and pictures of items, new items, and items that are not rented any more.

Existing orders never change with it. They carry their own copy of names and prices.
"""

from collections.abc import Collection, Sequence
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select

from app.core.errors import AppError, not_found
from app.domain.planning.pieces import MARKS, NEVER_DRAWN, PATTERNS
from app.domain.prices import dollars
from app.models import Activity, Damage, Item, ItemGroup, OldAddress, OrderLine, Refusal, Reservation, ReturnCount, StockChange, StockDay, StoredFile
from app.schemas.office import GroupIn, ItemIn, NewItemIn
from app.services import addresses
from app.services.catalog import Catalog, forget_catalog, load_catalog
from app.services.context import Context
from app.website.pictures import picture_of_item

# Columns that have the same name in the form and in the table, and those that have not
SAME = ("name", "summary", "included", "size_text", "need_text", "price", "setup_included", "setup_price", "replace_price", "setup_minutes",
        "cleaning_days", "guests_per_piece", "substitutes")  # fmt: skip
OTHERS = {"width": "width_ft", "depth": "depth_ft", "height": "height_ft", "weight": "weight_lb", "volume": "volume_cuft"}
COLUMNS = {name: name for name in SAME} | OTHERS
# How the history names a change. Everything else is called like its column.
LABELS = {
    "size_text": "size", "need_text": "hint how many", "setup_included": "setting up", "setup_price": "price of setting up",
    "replace_price": "price of a new one",
    "guests_per_piece": "guests for each piece", "substitutes": "what can take its place", "width_ft": "width", "depth_ft": "depth", "height_ft": "height",
    "weight_lb": "weight", "volume_cuft": "room in the truck", "group_id": "group", "paper_model": "drawing", "included": "what is included",
}  # fmt: skip
# What makes an item part of the past. Such an item can be switched off, but never deleted.
USED_BY = (OrderLine, Reservation, Refusal, ReturnCount, Damage)
LONGEST_CODE = 40
# Names that the drawing uses for its own signs and parts
RESERVED = MARKS | {"chair"}


def is_own(item: Item) -> bool:
    """One of the 46 items that came with a drawing and a paper model of their own."""
    return item.paper_model == item.code


def why_it_stays(item: Item) -> str:
    """The automatic drawing builds events from our own items, so most of them cannot be taken out of the catalog."""
    if not is_own(item) or item.code in NEVER_DRAWN:
        return ""
    return "The planner draws with this item, so it stays in the catalog. Its price, name, picture and number can be changed."


def used_items(ctx: Context, ids: Collection[int]) -> set[int]:
    """Those that an order, a wish of a customer or a count has named."""
    found = (ctx.db.scalars(select(table.item_id).where(table.item_id.in_(ids)).distinct()) for table in USED_BY)
    return {item_id for used in found for item_id in used if item_id is not None}


# ---------------------------------------------------------------- what the pages show


def overview(ctx: Context, text: str = "", group: str = "", with_old: bool = False) -> dict[str, Any]:
    """Items in their groups. Those that we do not rent any more come only when somebody asks for them."""
    catalog, words = load_catalog(ctx), text.lower().split()

    def fits(item: Item) -> bool:
        searched = f"{item.name} {item.code} {item.size_text}".lower()
        return (item.is_active or with_old) and all(word in searched for word in words)

    groups = [
        {
            "code": one.code, "name": one.name, "summary": one.summary, "address": one.slug, "path": addresses.path_of(ctx, one),
            "items": [row(catalog, item) for item in catalog.items.values() if item.group_id == one.id and fits(item)],
        }
        for one in catalog.groups.values() if group in ("", one.code)
    ]  # fmt: skip
    return {
        "groups": groups,
        "names": [[one.code, one.name] for one in catalog.groups.values()],
        "count": sum(item.is_active for item in catalog.items.values()),
        "old": sum(not item.is_active for item in catalog.items.values()),
    }


def row(catalog: Catalog, item: Item) -> dict[str, Any]:
    return {
        "id": item.id, "code": item.code, "name": item.name, "size_text": item.size_text, "price": str(item.price), "setup_included": item.setup_included,
        "setup_price": str(item.setup_price), "owned": item.owned, "cleaning_days": item.cleaning_days, "is_active": item.is_active,
        "is_own": is_own(item), "picture": picture_url(item), "model": catalog.model_of(item.code),
    }  # fmt: skip


def picture_url(item: Item) -> str:
    """The small picture for lists: the uploaded one, or the paper model by day."""
    if item.picture_id:
        return f"/api/files/{item.picture_id}"
    found = picture_of_item(item)
    return f"/pictures/items/day-{found.code}-small.avif" if found else ""


def detail(ctx: Context, item: Item) -> dict[str, Any]:
    """Everything that the form of one item needs."""
    catalog = load_catalog(ctx)
    return row(catalog, item) | {
        "fields": fields_of(catalog, item),
        "path": addresses.path_of(ctx, item),
        "picture_id": item.picture_id,
        "why_it_stays": why_it_stays(item),
        "is_used": bool(used_items(ctx, [item.id])),
        "history": history(ctx, item),
    }


def fields_of(catalog: Catalog, item: Item) -> dict[str, Any]:
    """The same shape as the form sends it back."""
    known = {name: getattr(item, column) for name, column in COLUMNS.items()}
    known |= {"group": catalog.group_of(item).code, "drawn_like": item.paper_model, "address": item.slug}
    return ItemIn.model_validate(known).model_dump(mode="json")


def choices(ctx: Context) -> dict[str, Any]:
    """What the form offers to choose from."""
    catalog = load_catalog(ctx)
    return {
        "groups": [[group.code, group.name] for group in catalog.groups.values()],
        "patterns": [[code, item.name] for code, item in catalog.items.items() if code in PATTERNS],
        "items": [[code, item.name] for code, item in catalog.items.items() if item.is_active],
    }


def history(ctx: Context, item: Item) -> list[dict[str, Any]]:
    rows = select(Activity).where(Activity.subject == "item", Activity.subject_id == item.id).order_by(Activity.id.desc()).limit(20)
    return [{"at": one.at.isoformat(), "actor": one.actor, "action": one.action, "old": one.old, "new": one.new} for one in ctx.db.scalars(rows)]


# ---------------------------------------------------------------- changes


def one_at_a_time(ctx: Context) -> None:
    """Codes and addresses are first compared and then written. Whoever changes the catalog waits for the one before."""
    ctx.db.execute(select(ItemGroup.id).order_by(ItemGroup.id).with_for_update())


def get_item(ctx: Context, code: str) -> Item:
    """Reads the item with a lock, so that two people cannot change it at the same moment."""
    one_at_a_time(ctx)
    item = ctx.db.scalar(select(Item).where(Item.code == code).with_for_update().execution_options(populate_existing=True))
    if item is None:
        raise not_found("item")
    return item


def add_item(ctx: Context, form: NewItemIn) -> Item:
    """A new item can be drawn, priced, reserved and loaded at once. It looks like one of ours, or like a box with its size."""
    return add_items(ctx, [form])[0]


def add_items(ctx: Context, forms: Sequence[NewItemIn]) -> list[Item]:
    one_at_a_time(ctx)
    codes, slugs = set(ctx.db.scalars(select(Item.code))), set(ctx.db.scalars(select(Item.slug)))
    position, items = ctx.db.scalar(select(func.max(Item.position))) or 0, []
    for number, form in enumerate(forms, 1):
        values = {column: getattr(form, name) for name, column in COLUMNS.items()}
        code, slug = new_code(form.code, form.name, codes), _free_address(form.address or form.name, slugs)
        item = Item(
            workspace_id=ctx.workspace_id, code=code, slug=slug, group_id=_group(ctx, form.group).id, owned=form.owned, paper_model=_pattern(form),
            position=position + number, **values,
        )  # fmt: skip
        codes.add(code)
        slugs.add(slug)
        items.append(item)
    ctx.db.add_all(items)
    ctx.db.flush()
    forget_catalog(ctx)
    for item in items:
        ctx.record("item", item.id, "added", "", f"{item.name}, {item.owned} pieces")
        _check_substitutes(ctx, item)
    return items


def differences(item: Item, form: ItemIn, group_id: int) -> list[tuple[str, Any, Any]]:
    """The column, its old and its new value, for everything that the form wants to change. The address has its own rules."""
    new = {column: getattr(form, name) for name, column in COLUMNS.items()} | {"group_id": group_id}
    if not is_own(item):
        new["paper_model"] = _pattern(form)
    return [(column, getattr(item, column), value) for column, value in new.items() if getattr(item, column) != value]


def difference_in_words(ctx: Context, column: str, old: Any, new: Any) -> tuple[str, str, str]:
    """As the history and the preview of an import show it: what, before and after."""
    return LABELS.get(column, column.replace("_", " ")), in_words(ctx, column, old), in_words(ctx, column, new)


def change_item(ctx: Context, item: Item, form: ItemIn) -> list[str]:
    """Writes what is different and returns the names of these fields. Every one of them stands in the history."""
    group, changed, before = _group(ctx, form.group), [], addresses.path_of(ctx, item)
    if form.address and form.address != item.slug:
        old = item.slug
        before = addresses.rename(ctx, item, form.address)
        if item.slug != old:
            changed.append("address")
            ctx.record("item", item.id, "address", old, item.slug)
    for column, before_it, value in differences(item, form, group.id):
        setattr(item, column, value)
        changed.append(column)
        ctx.record("item", item.id, *difference_in_words(ctx, column, before_it, value))
    ctx.db.flush()
    if "group_id" in changed:
        # The group is a part of the address.
        addresses.lead(ctx, before, addresses.path_of(ctx, item))
    forget_catalog(ctx)
    if "substitutes" in changed:
        _check_substitutes(ctx, item)
    return changed


def set_active(ctx: Context, item: Item, is_active: bool) -> None:
    if is_active == item.is_active:
        return
    if not is_active and (reason := why_it_stays(item)):
        raise AppError(409, "needed_for_drawing", reason)
    item.is_active = is_active
    ctx.record("item", item.id, "in the catalog again" if is_active else "taken out of the catalog")
    ctx.db.flush()
    forget_catalog(ctx)


def set_picture(ctx: Context, item: Item, file_id: int | None) -> None:
    if file_id is not None:
        file = ctx.db.get(StoredFile, (ctx.workspace_id, file_id))
        if file is None or file.audience != "public":
            raise AppError(422, "wrong_picture", "This picture is not there. Please upload it again.", {"file_id": "Upload it again."})
    if file_id == item.picture_id:
        return
    ctx.record("item", item.id, "picture", "own picture" if item.picture_id else "paper model", "own picture" if file_id else "paper model")
    item.picture_id = file_id
    ctx.db.flush()


def delete_item(ctx: Context, item: Item) -> None:
    """Only for items that no order has ever seen. Everything else stays readable for ever."""
    if is_own(item):
        raise AppError(409, "own_item", "This item came with the app and cannot be deleted. Items that we do not rent any more can be switched off.")
    if used_items(ctx, [item.id]):
        raise AppError(409, "item_is_used", "Orders or wishes of customers name this item, so it cannot be deleted. Switch it off instead.")
    remove_items(ctx, [item])


def remove_items(ctx: Context, items: Sequence[Item]) -> None:
    """The caller has made sure that nothing uses them."""
    ids, codes = [item.id for item in items], {item.code for item in items}
    for table in (StockChange, StockDay):
        ctx.db.execute(delete(table).where(table.item_id.in_(ids)))
    ctx.db.execute(delete(OldAddress).where(OldAddress.goal.in_([addresses.path_of(ctx, item) for item in items])))
    for other in load_catalog(ctx).items.values():
        if codes.intersection(other.substitutes):
            other.substitutes = [code for code in other.substitutes if code not in codes]
    for item in items:
        ctx.record("item", item.id, "deleted", item.name, "")
        ctx.db.delete(item)
    ctx.db.flush()
    forget_catalog(ctx)


def change_group(ctx: Context, code: str, form: GroupIn) -> ItemGroup:
    group = _group(ctx, code)
    for name in ("name", "summary"):
        old, new = getattr(group, name), getattr(form, name)
        if old != new:
            setattr(group, name, new)
            ctx.record("group", group.id, name, old, new)
    if form.address and form.address != group.slug:
        old = group.slug
        addresses.rename(ctx, group, form.address)
        ctx.record("group", group.id, "address", old, group.slug)
    ctx.db.flush()
    forget_catalog(ctx)
    return group


# ---------------------------------------------------------------- rules


def new_code(wish: str, name: str, known: Collection[str]) -> str:
    """The code is on load lists and in import files, and it never changes."""
    code = wish or addresses.slug_of(name)[:LONGEST_CODE].strip("-")
    if len(code) < 2 or code != addresses.slug_of(code):
        better = addresses.slug_of(code) if len(addresses.slug_of(code)) > 1 else "fire-pit"
        rule = f"small letters, numbers and hyphens, for example {better}."
        raise AppError(422, "wrong_code", f"A code has {rule}", {"code": rule.capitalize()})
    if code in RESERVED or code.startswith(("tent-", "box")):
        help_text = "The planner uses this code for its own drawings, for example everything that begins with tent-. Please choose another one."
        raise AppError(422, "reserved_code", help_text, {"code": "The planner uses this code itself. Please choose another one."})
    if code not in known:
        return code
    if wish:
        raise AppError(409, "code_taken", f"The code {code} belongs to another item.", {"code": "Another item has this code."})
    return next(other for number in range(2, 1000) if (other := f"{code[: LONGEST_CODE - 4]}-{number}") not in known)


def _free_address(text: str, known: Collection[str]) -> str:
    slug = addresses.slug_of(text) or "item"
    return slug if slug not in known else next(other for number in range(2, 1000) if (other := f"{slug[:76]}-{number}") not in known)


def _group(ctx: Context, code: str) -> ItemGroup:
    group = ctx.db.scalar(select(ItemGroup).where(ItemGroup.code == code))
    if group is None:
        raise AppError(422, "unknown_group", "This group does not exist.", {"group": "Please choose one from the list."})
    return group


def _pattern(form: ItemIn) -> str:
    if form.drawn_like and form.drawn_like not in PATTERNS:
        raise AppError(422, "wrong_pattern", "Items cannot be drawn like this one.", {"drawn_like": "Please choose one from the list."})
    return form.drawn_like


def _check_substitutes(ctx: Context, item: Item) -> None:
    if not item.substitutes:
        return
    known = load_catalog(ctx).items
    unknown = [code for code in item.substitutes if code not in known or code == item.code]
    if unknown:
        raise AppError(422, "unknown_item", f"There is no other item with the code {', '.join(unknown)}.", {"substitutes": "Please choose from the list."})


def in_words(ctx: Context, column: str, value: Any) -> str:
    """An old or new value as the history shows it."""
    match column:
        case "group_id":
            return ctx.db.scalars(select(ItemGroup.name).where(ItemGroup.id == value)).one()
        case "price" | "setup_price" | "replace_price":
            return dollars(value)
        case "substitutes":
            return ", ".join(value)
        case "paper_model":
            return f"like {value}" if value else "a box"
        case "setup_included":
            return "included" if value else "an option"
    if isinstance(value, Decimal):
        return f"{float(value):g}"
    return "" if value is None else str(value)
