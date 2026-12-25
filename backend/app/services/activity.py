"""Who changed what: the history of one thing, and everything together for the owner."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select

from app.models import Activity, Customer, GuideArticle, ImportBatch, Inquiry, Item, ItemGroup, Member, Order
from app.services.context import Context
from app.services.search import fits

PAGE = 50
# Reports of a crew without a signal arrive later than they happened, so the time counts and not the number.
NEWEST = (Activity.at.desc(), Activity.id.desc())


def facts(row: Activity) -> dict[str, Any]:
    return {"id": row.id, "at": row.at.isoformat(), "actor": row.actor, "action": row.action, "old": row.old, "new": row.new}


def history_of(ctx: Context, subject: str, subject_id: int, most: int = 200) -> list[dict[str, Any]]:
    rows = select(Activity).where(Activity.subject == subject, Activity.subject_id == subject_id).order_by(*NEWEST).limit(most)
    return [facts(row) for row in ctx.db.scalars(rows)]


def history_of_all(ctx: Context, subject: str, most: int) -> list[dict[str, Any]]:
    """The newest changes of a subject that has no page for each thing, for example the settings."""
    return [facts(row) for row in ctx.db.scalars(select(Activity).where(Activity.subject == subject).order_by(*NEWEST).limit(most))]


# ---------------------------------------------------------------- everything together

# Name and address of the things with these ids
Names = Callable[[Context, set[int]], Iterable[tuple[int, str, str]]]


def _orders(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for order_id, number, title in ctx.db.execute(select(Order.id, Order.number, Order.title).where(Order.id.in_(ids))):
        yield order_id, f"F-{number} {title}", f"/office/orders/{order_id}"


def _customers(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for customer_id, name in ctx.db.execute(select(Customer.id, Customer.name).where(Customer.id.in_(ids))):
        yield customer_id, name, f"/office/customers/{customer_id}"


def _messages(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for inquiry in ctx.db.scalars(select(Inquiry).where(Inquiry.id.in_(ids))):
        yield inquiry.id, inquiry.subject or " ".join(inquiry.body.split()[:6]), f"/office/inbox/{inquiry.id}"


def _items(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for item_id, code, name in ctx.db.execute(select(Item.id, Item.code, Item.name).where(Item.id.in_(ids))):
        yield item_id, name, f"/office/catalog/{code}"


def _groups(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for group_id, name in ctx.db.execute(select(ItemGroup.id, ItemGroup.name).where(ItemGroup.id.in_(ids))):
        yield group_id, name, "/office/catalog"


def _imports(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for batch_id, name in ctx.db.execute(select(ImportBatch.id, ImportBatch.file_name).where(ImportBatch.id.in_(ids))):
        yield batch_id, name, f"/office/catalog/import/{batch_id}"


def _articles(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for article_id, title in ctx.db.execute(select(GuideArticle.id, GuideArticle.title).where(GuideArticle.id.in_(ids))):
        yield article_id, title, f"/office/guide/{article_id}"


def _members(ctx: Context, ids: set[int]) -> Iterable[tuple[int, str, str]]:
    for member_id, name in ctx.db.execute(select(Member.id, Member.name).where(Member.id.in_(ids))):
        yield member_id, name, "/office/team"


def _nothing(_ctx: Context, _ids: set[int]) -> Iterable[tuple[int, str, str]]:
    return ()


@dataclass(frozen=True, slots=True)
class Area:
    """One choice of the filter, with the subjects that belong to it and a page for those that have none of their own."""

    name: str
    subjects: dict[str, Names]
    page: str = ""


AREAS = {
    "orders": Area("Orders", {"order": _orders}),
    "customers": Area("Customers and messages", {"customer": _customers, "inquiry": _messages, "email": _nothing}, "/office/outbox"),
    "catalog": Area("Catalog and stock", {"item": _items, "group": _groups, "import": _imports}, "/office/catalog"),
    "website": Area("Website and guide", {"page_text": _nothing, "page": _nothing, "article": _articles}, "/office/website"),
    "company": Area("Settings, team and exports", {"setting": _nothing, "member": _members, "export": _nothing}, "/office/settings"),
}
SUBJECTS = {subject: (area.page, names) for area in AREAS.values() for subject, names in area.subjects.items()}


def listing(ctx: Context, area: str = "", actor: str = "", text: str = "", page: int = 1) -> dict[str, Any]:
    """The newest first, with the name and the address of the thing that was changed."""
    found = select(Activity)
    if area in AREAS:
        found = found.where(Activity.subject.in_(AREAS[area].subjects))
    if actor:
        found = found.where(Activity.actor == actor)
    found = found.where(*fits(text, Activity.action, Activity.old, Activity.new))
    count = ctx.db.scalar(select(func.count()).select_from(found.subquery())) or 0
    rows = list(ctx.db.scalars(found.order_by(*NEWEST).limit(PAGE).offset((max(page, 1) - 1) * PAGE)))
    about = _names_of(ctx, rows)
    return {
        "count": count,
        "page": page,
        "pages": max(1, -(-count // PAGE)),
        "areas": [[key, area.name] for key, area in AREAS.items()],
        "actors": list(ctx.db.scalars(select(Activity.actor).distinct().order_by(Activity.actor))),
        "lines": [facts(row) | about[row.subject, row.subject_id] for row in rows],
    }


def _names_of(ctx: Context, rows: list[Activity]) -> dict[tuple[str, int | None], dict[str, str]]:
    """One question to the database for each kind of thing, not one for each line."""
    wanted: dict[str, set[int]] = {}
    for row in rows:
        wanted.setdefault(row.subject, set()).add(row.subject_id or 0)
    found = {
        (subject, subject_id): {"name": name, "link": link}
        for subject, ids in wanted.items() if subject in SUBJECTS
        for subject_id, name, link in SUBJECTS[subject][1](ctx, ids)
    }  # fmt: skip
    return {
        (row.subject, row.subject_id): found.get((row.subject, row.subject_id or 0), {"name": "", "link": SUBJECTS.get(row.subject, ("",))[0]}) for row in rows
    }
