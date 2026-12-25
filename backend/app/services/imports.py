"""Items from a spreadsheet: read the file, match its columns, look at every row, import in one step, and undo it if needed.

A row becomes the same form that the owner fills in by hand. So a list can never do more than the page of an item, and it
is refused with the same words.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, select

from app.core.clock import day_text
from app.core.errors import AppError, not_found
from app.domain.sheets import Unreadable, guess, number, plain, read_sheet
from app.models import ImportBatch, ImportRow, Item, Member
from app.schemas.mistakes import field_words
from app.schemas.office import ItemIn, NewItemIn
from app.services import item_editor as editor
from app.services.catalog import Catalog, forget_catalog, load_catalog
from app.services.context import Context
from app.services.stock_changes import most_needed, set_owned

OPEN, DONE, UNDONE = "open", "done", "undone"
NEW, CHANGE, SAME, WRONG = "new", "change", "same", "wrong"
PAGE = 50


@dataclass(frozen=True, slots=True)
class Column:
    """One of our fields, and how lists from other programs may call it."""

    key: str
    label: str
    others: tuple[str, ...]
    is_number: bool = False


COLUMNS = (
    Column("code", "Code", ("item code", "item no", "item number", "sku", "article")),
    Column("name", "Name", ("item", "item name", "product", "product name", "title")),
    Column("group", "Group", ("category", "type", "department")),
    Column("price", "Price", ("rental price", "price per event", "rate", "rent"), True),
    Column("owned", "Number owned", ("owned", "we own", "quantity", "qty", "stock", "count", "pieces"), True),
    Column("replace_price", "Price of a new one", ("replacement price", "replacement cost", "replacement value", "new price"), True),
    Column("size_text", "Size", ("dimensions", "measures")),
    Column("width", "Width in ft", ("width", "width ft"), True),
    Column("depth", "Depth in ft", ("depth", "depth ft", "length", "length ft", "length in ft"), True),
    Column("height", "Height in ft", ("height", "height ft"), True),
    Column("weight", "Weight in lb", ("weight", "weight lb", "weight lbs", "lbs"), True),
    Column("volume", "Volume in cu ft", ("volume", "volume cu ft", "cubic feet", "cu ft", "cuft"), True),
    Column("setup_price", "Price of setting up", ("setup price", "setup", "set up"), True),
    Column("setup_minutes", "Setup minutes", ("minutes", "setup time"), True),
    Column("cleaning_days", "Cleaning days", ("cleaning",), True),
    Column("summary", "Description", ("summary", "text", "short text", "details")),
    Column("included", "What is included", ("included", "includes")),
)
BY_KEY = {column.key: column for column in COLUMNS}
# Every row needs its code, because it tells new items from known ones. The rest comes from the form of a new item.
NEEDED = {"code"} | {name for name, one in NewItemIn.model_fields.items() if one.is_required()}


@dataclass(slots=True)
class Checked:
    """What a row of the list would do."""

    row: ImportRow
    code: str = ""
    name: str = ""
    problems: list[dict[str, str]] = field(default_factory=list)
    form: NewItemIn | None = None
    item: Item | None = None
    # What, before and after, in words
    changes: list[tuple[str, str, str]] = field(default_factory=list)

    @property
    def action(self) -> str:
        if self.problems or self.form is None:
            return WRONG
        if self.item is None:
            return NEW
        return CHANGE if self.changes else SAME


# ---------------------------------------------------------------- the file


def upload(ctx: Context, data: bytes, file_name: str) -> ImportBatch:
    """Keeps the rows as they are. Nothing in the catalog changes yet. A list that was never imported makes room for the new one."""
    try:
        sheet = read_sheet(data)
    except Unreadable as error:
        raise AppError(422, "unreadable_file", str(error), {"file": str(error)}) from error
    old = select(ImportBatch.id).where(ImportBatch.state == OPEN)
    ctx.db.execute(delete(ImportRow).where(ImportRow.batch_id.in_(old)))
    ctx.db.execute(delete(ImportBatch).where(ImportBatch.state == OPEN))
    batch = ImportBatch(
        workspace_id=ctx.workspace_id, file_name=file_name.strip()[-120:] or "list.csv", state=OPEN, columns=sheet.head,
        mapping=guess(sheet.head, {column.key: (column.label, *column.others) for column in COLUMNS}), member_id=ctx.actor.member_id, created_at=ctx.now,
    )  # fmt: skip
    ctx.db.add(batch)
    ctx.db.flush()
    ctx.db.add_all(ImportRow(workspace_id=ctx.workspace_id, batch_id=batch.id, number=line, cells=cells) for line, cells in sheet.rows)
    ctx.db.flush()
    return batch


def get_batch(ctx: Context, batch_id: int, lock: bool = False) -> ImportBatch:
    found = select(ImportBatch).where(ImportBatch.id == batch_id)
    batch = ctx.db.scalar(found.with_for_update().execution_options(populate_existing=True) if lock else found)
    if batch is None:
        raise not_found("list")
    return batch


def match_columns(ctx: Context, batch: ImportBatch, mapping: dict[str, int | None]) -> None:
    if batch.state != OPEN:
        raise AppError(409, "already_imported", "This list was imported already.")
    chosen = {key: index for key, index in mapping.items() if index is not None}
    if chosen.keys() - BY_KEY.keys() or any(not 0 <= index < len(batch.columns) for index in chosen.values()):
        raise AppError(422, "unknown_column", "This column does not exist.")
    batch.mapping = chosen
    ctx.db.flush()


# ---------------------------------------------------------------- the rows


def check(ctx: Context, batch: ImportBatch) -> list[Checked]:
    """Looks at every row against the catalog of this moment."""
    catalog, needed = load_catalog(ctx), most_needed(ctx)
    groups = {plain(word): group.code for group in catalog.groups.values() for word in (group.code, group.name, group.slug)}
    rows = ctx.db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.number))
    found, lines = [], dict[str, int]()
    for row in rows:
        one = _check_row(ctx, batch, row, catalog, groups)
        if one.code in lines:
            _wrong(one, batch, "code", f"The code {one.code} is already in line {lines[one.code]}.")
        elif one.code:
            lines[one.code] = row.number
        if one.item and one.form:
            count, day = needed.get(one.item.id, (0, ctx.today))
            if one.form.owned < min(count, one.item.owned):
                words = f"Orders need {count:,} of these on {day_text(day)}. Lower the number on the page of the item, where you decide what happens."
                _wrong(one, batch, "owned", words)
        found.append(one)
    return found


def _check_row(ctx: Context, batch: ImportBatch, row: ImportRow, catalog: Catalog, groups: dict[str, str]) -> Checked:
    cells = {key: row.cells[index] for key, index in batch.mapping.items() if row.cells[index]}
    one = Checked(row, code=cells.get("code", "").lower(), name=cells.get("name", ""))
    if len(row.cells) > len(batch.columns):
        words = f"This line has {len(row.cells)} cells, but the first line has {len(batch.columns)}. Text with a comma needs quotation marks."
        one.problems.append({"column": "The whole line", "text": words})
        return one
    values: dict[str, Any] = {}
    for key, cell in cells.items():
        try:
            values[key] = _value(key, cell, groups, catalog)
        except ValueError as error:
            _wrong(one, batch, key, str(error))
    one.item = catalog.items.get(one.code)
    # An empty cell never deletes anything: a known item keeps what it has.
    known = editor.fields_of(catalog, one.item) | {"owned": one.item.owned} if one.item else {}
    if one.item is None:
        _check_code(one, batch, catalog)
    one.name = one.name or (one.item.name if one.item else "")
    try:
        one.form = NewItemIn.model_validate(known | values | {"code": one.code})
    except ValidationError as error:
        for mistake in reversed(error.errors()):
            key, words = field_words(mistake)
            # What could not be read at all has its sentence already.
            if key in values or key not in cells:
                _wrong(one, batch, key, words)
    if one.item and one.form:
        group_id = next(group.id for group in catalog.groups.values() if group.code == one.form.group)
        one.changes = [editor.difference_in_words(ctx, *change) for change in editor.differences(one.item, one.form, group_id)]
        if one.form.owned != one.item.owned:
            one.changes.append(("number owned", f"{one.item.owned:,}", f"{one.form.owned:,}"))
    return one


def _value(key: str, cell: str, groups: dict[str, str], catalog: Catalog) -> Any:
    if BY_KEY[key].is_number:
        return number(cell)
    if key == "code":
        return cell.lower()
    if key == "group":
        if plain(cell) not in groups:
            raise ValueError(f"We have no group {cell[:40]}. Choose one of these: {', '.join(group.name for group in catalog.groups.values())}.")
        return groups[plain(cell)]
    return cell


def _check_code(one: Checked, batch: ImportBatch, catalog: Catalog) -> None:
    if not one.code:
        _wrong(one, batch, "code", "Every item needs its own code.")
        return
    try:
        editor.new_code(one.code, "", catalog.items)
    except AppError as error:
        _wrong(one, batch, "code", error.fields["code"])


def _wrong(one: Checked, batch: ImportBatch, key: str, words: str) -> None:
    """The mistake is named with the title that the column has in the file."""
    index = batch.mapping.get(key)
    column = batch.columns[index] if index is not None else BY_KEY[key].label if key in BY_KEY else key
    if not any(problem["column"] == column for problem in one.problems):
        one.problems.append({"column": column, "text": words})


# ---------------------------------------------------------------- import and undo


def run(ctx: Context, batch: ImportBatch, expected: int) -> None:
    """All good rows in one step, or none of them. `expected` is the number that the person has seen on the button."""
    if batch.state != OPEN:
        raise AppError(409, "already_imported", "This list was imported already.")
    editor.one_at_a_time(ctx)
    codes = select(func.lower(ImportRow.cells[batch.mapping.get("code", 0)].astext)).where(ImportRow.batch_id == batch.id)
    _lock_items(ctx, Item.code.in_(codes))
    found = check(ctx, batch)
    good = [one for one in found if one.action in (NEW, CHANGE)]
    if len(good) != expected:
        raise AppError(409, "changed_meanwhile", "The catalog has changed since you looked at the list. Please look again.")
    if not good:
        raise AppError(422, "nothing_to_import", "No row of this list would change anything.")
    for one in found:
        one.row.action, one.row.problems, one.row.item_id = one.action, one.problems, one.item.id if one.item else None
    for one in good:
        if one.item and one.form:
            _change(ctx, one, one.item, one.form)
    new = [one for one in good if one.action == NEW and one.form]
    for one, item in zip(new, editor.add_items(ctx, [one.form for one in new if one.form]) if new else [], strict=True):
        one.row.item_id = item.id
    batch.state, batch.done_at = DONE, ctx.now
    ctx.record("import", batch.id, "list imported", "", f"{batch.file_name}: {len(new)} new, {len(good) - len(new)} changed")
    ctx.db.flush()


def _change(ctx: Context, one: Checked, item: Item, form: NewItemIn) -> None:
    """Remembers for every changed field what it was, so that it can go back."""
    before = editor.fields_of(load_catalog(ctx), item) | {"owned": item.owned}
    after = form.model_dump(mode="json")
    changed = {key: [before[key], after[key]] for key in BY_KEY if key in before and before[key] != after[key]}
    one.row.before = {"fields": changed, "words": [list(change) for change in one.changes]}
    editor.change_item(ctx, item, form)
    if form.owned != item.owned:
        set_owned(ctx, item.id, form.owned, "Imported list")


def undo(ctx: Context, batch: ImportBatch) -> None:
    """New items disappear, and changed ones get their old values back. What somebody has changed since then stays."""
    if batch.state != DONE:
        raise AppError(409, "not_imported", "There is nothing to undo.")
    editor.one_at_a_time(ctx)
    rows = list(ctx.db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id, ImportRow.action.in_([NEW, CHANGE]))))
    items = _lock_items(ctx, Item.id.in_([row.item_id for row in rows]))
    new = [items[row.item_id] for row in rows if row.action == NEW and row.item_id in items]
    if used := editor.used_items(ctx, [item.id for item in new]):
        names = ", ".join(item.name for item in new if item.id in used)
        raise AppError(409, "item_is_used", f"Orders or wishes of customers already name {names}. So this import cannot be undone any more.")
    if new:
        editor.remove_items(ctx, new)
    for row in rows:
        if row.action == CHANGE and row.item_id in items:
            _put_back(ctx, items[row.item_id], row.before["fields"])
    batch.state = UNDONE
    ctx.record("import", batch.id, "import undone", batch.file_name, "")
    ctx.db.flush()


def _put_back(ctx: Context, item: Item, fields: dict[str, list[Any]]) -> None:
    now = editor.fields_of(load_catalog(ctx), item)
    imported = ItemIn.model_validate(now | {key: new for key, (_, new) in fields.items() if key != "owned"})
    untouched = {key: old for key, (old, _) in fields.items() if key != "owned" and getattr(imported, key) == getattr(ItemIn.model_validate(now), key)}
    editor.change_item(ctx, item, ItemIn.model_validate(now | untouched))
    old, new = fields.get("owned", (None, None))
    if old is None or item.owned != new:
        return
    try:
        set_owned(ctx, item.id, old, "Import undone")
    except AppError as error:
        words = f"Orders already count on the new number of {item.name}. So this import cannot be undone any more."
        raise AppError(409, "item_is_used", words) from error


def _lock_items(ctx: Context, which: Any) -> dict[int | None, Item]:
    """In the same order as every booking does it, so that nobody waits in a circle."""
    rows = ctx.db.scalars(select(Item).where(which).order_by(Item.id).with_for_update().execution_options(populate_existing=True))
    forget_catalog(ctx)
    return {item.id: item for item in rows}


# ---------------------------------------------------------------- what the pages show


def batches(ctx: Context) -> list[dict[str, Any]]:
    """The last lists, the newest first."""
    rows = ctx.db.execute(
        select(ImportBatch, Member.name).outerjoin(Member, Member.id == ImportBatch.member_id).order_by(ImportBatch.id.desc()).limit(20)
    ).all()
    counted = select(ImportRow.batch_id, ImportRow.action, func.count()).where(ImportRow.batch_id.in_([row.ImportBatch.id for row in rows]))
    counts: dict[int, dict[str, int]] = {}
    for batch_id, action, count in ctx.db.execute(counted.group_by(ImportRow.batch_id, ImportRow.action)):
        counts.setdefault(batch_id, {})[action or "open"] = count
    return [_facts(row.ImportBatch, row.name) | {"counts": counts.get(row.ImportBatch.id, {})} for row in rows]


def _facts(batch: ImportBatch, name: str | None) -> dict[str, Any]:
    return {
        "id": batch.id, "file_name": batch.file_name, "state": batch.state, "at": batch.created_at.isoformat(),
        "done_at": batch.done_at.isoformat() if batch.done_at else None, "by": name or "",
    }  # fmt: skip


def detail(ctx: Context, batch: ImportBatch, only_wrong: bool = False, page: int = 1) -> dict[str, Any]:
    """The matched columns and one page of rows. An open list is checked again each time, a finished one shows what was done."""
    lines = [_line(one) for one in check(ctx, batch)] if batch.state == OPEN else _done_lines(ctx, batch)
    shown = [line for line in lines if line["action"] == WRONG] if only_wrong else lines
    first = ctx.db.scalars(select(ImportRow.cells).where(ImportRow.batch_id == batch.id).order_by(ImportRow.number).limit(1)).first() or []
    member = ctx.db.scalar(select(Member.name).where(Member.id == batch.member_id))
    return _facts(batch, member) | {
        "columns": [{"title": title, "sample": first[i] if i < len(first) else ""} for i, title in enumerate(batch.columns)],
        "fields": [{"key": one.key, "label": one.label, "is_needed": one.key in NEEDED, "column": batch.mapping.get(one.key)} for one in COLUMNS],
        "counts": dict(Counter(line["action"] for line in lines)),
        "rows": shown[(page - 1) * PAGE : page * PAGE],
        "page": page,
        "pages": max(1, -(-len(shown) // PAGE)),
    }


def _line(one: Checked) -> dict[str, Any]:
    changes: Sequence[Sequence[str]] = one.changes if one.action == CHANGE else ()
    return {"line": one.row.number, "code": one.code, "name": one.name, "action": one.action, "problems": one.problems, "changes": [*map(list, changes)]}


def _done_lines(ctx: Context, batch: ImportBatch) -> list[dict[str, Any]]:
    def cell(row: ImportRow, key: str) -> str:
        index = batch.mapping.get(key)
        return row.cells[index] if index is not None and index < len(row.cells) else ""

    rows = ctx.db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.number))
    names = {item.id: item.name for item in load_catalog(ctx).items.values()}
    return [
        {
            "line": row.number, "code": cell(row, "code").lower(), "name": cell(row, "name") or names.get(row.item_id or 0, ""), "action": row.action,
            "problems": row.problems, "changes": row.before.get("words", []),
        }
        for row in rows
    ]  # fmt: skip
