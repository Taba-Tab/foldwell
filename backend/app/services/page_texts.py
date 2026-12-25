"""The words of the website: the original text, what the owner has published, and drafts that nobody else sees.

The originals are in app/data/website.py. The table holds only changes, so a text that nobody has touched can still be improved in the code.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select

from app.core.clock import day_text, first_saturday
from app.core.errors import AppError, not_found
from app.core.settings import get_settings
from app.data.places import general_place
from app.data.website import ALL_PAGES, LIST, PICTURE, Field, PageFact, area_page
from app.domain.prices import dollars, percent
from app.models import EventIdea, Item, Member, PageText, PageTextVersion, StoredFile, Truck, Zone
from app.services import addresses
from app.services.catalog import zones
from app.services.context import Context
from app.services.links import mistake_in

NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


def in_words(number: int) -> str:
    return NUMBERS[number] if 0 <= number < len(NUMBERS) else str(number)


def plain_dollars(value: Any) -> str:
    """$140 instead of $140.00"""
    return dollars(value).removesuffix(".00")


def facts(ctx: Context) -> dict[str, str]:
    """What the words in braces stand for. They come from the settings, so a text never contradicts the prices."""
    if "website_facts" not in ctx.__dict__:
        terms = ctx.terms
        ctx.__dict__["website_facts"] = {
            "items": str(ctx.db.scalar(select(func.count()).select_from(Item).where(Item.is_active))),
            "trucks": in_words(ctx.db.scalar(select(func.count()).select_from(Truck).where(Truck.is_active)) or 0),
            "deposit": percent(terms.booking.deposit_percent),
            "balance_days": str(terms.booking.balance_due_days),
            "full_payment_days": str(terms.booking.full_payment_days),
            "hold_minutes": str(terms.booking.checkout_hold_minutes),
            "office_hold_days": in_words(terms.booking.office_hold_days),
            "quote_days": str(terms.booking.quote_days),
            "full_refund_days": str(terms.cancel.full_refund_days),
            "half_deposit_days": str(terms.cancel.half_deposit_days),
            "included_days": in_words(int(terms.prices.included_days)),
            "extra_day": percent(terms.prices.extra_day_percent),
            "weekday_less": percent(terms.prices.weekday_percent),
            "weights": plain_dollars(terms.prices.weights_per_sqft),
            "exact_window": plain_dollars(terms.prices.exact_window),
            "late_pickup": plain_dollars(terms.prices.late_pickup),
            "waiver": percent(terms.prices.waiver_percent),
            "tax": percent(terms.prices.tax_percent),
            "phone": terms.business.phone,
            "email": terms.business.email,
            "hours": terms.business.hours,
            "example_day": day_text(first_saturday(ctx.today), year=True),
        }
    found: dict[str, str] = ctx.__dict__["website_facts"]
    return found


def fill(text: str, known: Mapping[str, str]) -> str:
    """Puts the facts into a text. A word in braces that we do not know stays as it is, so a typing error never breaks a page."""
    return re.sub(r"\{(\w+)\}", lambda match: known.get(match[1], match[0]), text)


def plain(text: str) -> str:
    """A text without its signs for links, lists and strong words."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\s+", " ", re.sub(r"\*\*|(?m:^- )", "", text)).strip()


@dataclass(frozen=True, slots=True)
class Words:
    """All texts of one page. In a template: t('headline'), t.lines('tips'), t.paragraphs('story')."""

    key: str
    texts: Mapping[str, str]
    facts: Mapping[str, str]
    # True in the preview of the owner
    has_drafts: bool = False

    def __call__(self, name: str) -> str:
        return fill(self.texts[name], self.facts)

    def lines(self, name: str) -> list[str]:
        return [line.strip() for line in self(name).splitlines() if line.strip()]

    def paragraphs(self, name: str) -> list[str]:
        return [part.strip() for part in re.split(r"\n\s*\n", self(name)) if part.strip()]


def changed(ctx: Context) -> dict[str, PageText]:
    """Everything that somebody has changed, read once per request."""
    if "website_texts" not in ctx.__dict__:
        ctx.__dict__["website_texts"] = {row.key: row for row in ctx.db.scalars(select(PageText))}
    found: dict[str, PageText] = ctx.__dict__["website_texts"]
    return found


def shown(row: PageText | None, original: str, drafts: bool) -> str:
    if row and drafts and row.draft is not None:
        return row.draft
    return row.published if row and row.published is not None else original


def pages(ctx: Context) -> dict[str, PageFact]:
    """All pages with texts: the fixed ones, the ideas, and one for every town we drive to."""
    if "website_pages" not in ctx.__dict__:
        found = {key: page for key, page in ALL_PAGES.items() if not key.startswith("area/") and (key != "about" or get_settings().demo_mode)}
        for zone in zones(ctx):
            key = f"area/{zone.code}"
            found[key] = ALL_PAGES.get(key) or area_page(general_place(zone.code, zone.name))
        ctx.__dict__["website_pages"] = found
    known: dict[str, PageFact] = ctx.__dict__["website_pages"]
    return known


def words_of(ctx: Context, key: str, drafts: bool = False) -> Words:
    """The texts of a page. Only the preview of the owner asks for drafts."""
    rows = changed(ctx)
    return Words(key, {one.name: shown(rows.get(f"{key}/{one.name}"), one.text, drafts) for one in pages(ctx)[key].fields}, facts(ctx), drafts)


# ---------------------------------------------------------------- for the owner


def page_of(ctx: Context, key: str) -> PageFact:
    if key not in pages(ctx):
        raise not_found("page")
    return pages(ctx)[key]


def field_of(ctx: Context, key: str) -> tuple[PageFact, Field]:
    page_key, _, name = key.rpartition("/")
    page = page_of(ctx, page_key)
    if name not in page.by_name:
        raise not_found("text")
    return page, page.by_name[name]


def place_of(ctx: Context, key: str) -> EventIdea | Zone | None:
    """The idea or the town of a page, whose address can be renamed. All other pages have a fixed address."""
    kind, _, code = key.partition("/")
    if kind == "idea":
        return ctx.db.scalar(select(EventIdea).where(EventIdea.code == code))
    return ctx.db.scalar(select(Zone).where(Zone.code == code)) if kind == "area" else None


def path_of(ctx: Context, key: str) -> str:
    place = place_of(ctx, key)
    return addresses.path_of(ctx, place) if place else page_of(ctx, key).address


def rename(ctx: Context, key: str, address: str) -> None:
    place = place_of(ctx, key)
    if place is None:
        raise AppError(409, "fixed_address", "The address of this page cannot be changed.")
    old = place.slug
    addresses.rename(ctx, place, address)
    if place.slug != old:
        ctx.record("page", place.id, f"address of {page_of(ctx, key).name}", old, place.slug)


def checked(ctx: Context, field: Field, value: str) -> str:
    """The same line ends everywhere, not too long, and never empty where the page needs a word."""
    value = value.replace("\r\n", "\n").strip()
    if field.kind == PICTURE:
        is_known = value.isdigit() and ctx.db.scalar(select(StoredFile.id).where(StoredFile.id == int(value), StoredFile.audience == "public"))
        if value and not is_known:
            raise AppError(422, "wrong_picture", "This picture is not here any more. Please upload it again.", {field.name: "Please upload it again."})
        return value
    if not value:
        raise AppError(422, "empty_text", "The page needs a text here.", {field.name: "Write something, or go back to the original."})
    if len(value) > field.most:
        raise AppError(422, "long_text", f"This place has room for {field.most} characters.", {field.name: f"Please shorten it by {len(value) - field.most}."})
    if "\n" in value and field.kind not in (LIST, "text"):
        raise AppError(422, "one_line", "This place has room for one line only.", {field.name: "Please remove the line break."})
    if mistake := mistake_in(ctx, value, facts(ctx)):
        raise AppError(422, "wrong_text", mistake, {field.name: mistake})
    return value


def row_for(ctx: Context, key: str) -> PageText:
    row = ctx.db.scalar(select(PageText).where(PageText.key == key).with_for_update())
    if row is None:
        row = PageText(workspace_id=ctx.workspace_id, key=key, published=None, draft=None)
        ctx.db.add(row)
        ctx.db.flush()
    ctx.__dict__.pop("website_texts", None)
    return row


def save_draft(ctx: Context, key: str, value: str) -> None:
    _, field = field_of(ctx, key)
    value = checked(ctx, field, value)
    row = row_for(ctx, key)
    row.draft = None if value == shown(row, field.text, drafts=False) else value


def drop_drafts(ctx: Context, key: str) -> None:
    """Throws away everything on a page that is not published."""
    page_of(ctx, key)
    for row in ctx.db.scalars(select(PageText).where(PageText.key.startswith(f"{key}/", autoescape=True), PageText.draft.is_not(None)).with_for_update()):
        row.draft = None
    ctx.__dict__.pop("website_texts", None)


def publish(ctx: Context, key: str, value: str | None = None) -> None:
    """Makes a draft, or the given value, visible at once. The old text stays in the history."""
    page, field = field_of(ctx, key)
    row = row_for(ctx, key)
    value = checked(ctx, field, value) if value is not None else row.draft
    old = shown(row, field.text, drafts=False)
    row.draft = None
    if value is None or value == old:
        return
    row.published = value
    ctx.db.add(PageTextVersion(workspace_id=ctx.workspace_id, page_text_id=row.id, value=value, published_at=ctx.now, member_id=ctx.actor.member_id))
    ctx.record("page_text", row.id, f"published {page.name}: {field.label}", old, value)
    ctx.db.flush()


def save_page(ctx: Context, key: str, values: Mapping[str, str], is_public: bool) -> None:
    """The whole form of a page. Only what differs is written, and all mistakes are named together."""
    page, rows = page_of(ctx, key), changed(ctx)
    clean: dict[str, str] = {}
    wrong: dict[str, str] = {}
    for name, value in values.items():
        field_of(ctx, f"{key}/{name}")
        try:
            clean[name] = checked(ctx, page.by_name[name], value)
        except AppError as error:
            wrong |= error.fields
    if wrong:
        raise AppError(422, "wrong_texts", "Some texts do not fit yet. Nothing was saved.", wrong)
    for name, value in clean.items():
        row, original = rows.get(f"{key}/{name}"), page.by_name[name].text
        if is_public and (value != shown(row, original, drafts=False) or (row and row.draft is not None)):
            publish(ctx, f"{key}/{name}", value)
        elif not is_public and value != shown(row, original, drafts=True):
            save_draft(ctx, f"{key}/{name}", value)


def history(ctx: Context, key: str) -> list[dict[str, Any]]:
    """All published versions, the newest first. The original text is always the last one."""
    _, field = field_of(ctx, key)
    rows = ctx.db.execute(
        select(PageTextVersion, Member.name)
        .join(PageText, PageText.id == PageTextVersion.page_text_id)
        .outerjoin(Member, Member.id == PageTextVersion.member_id)
        .where(PageText.key == key)
        .order_by(PageTextVersion.id.desc())
        .limit(50)
    )
    versions = [{"value": row.value, "at": row.published_at.isoformat(), "by": name or ""} for row, name in rows]
    return [*versions, {"value": field.text, "at": None, "by": ""}]


def page_for_editing(ctx: Context, key: str) -> dict[str, Any]:
    fact, rows, known = page_of(ctx, key), changed(ctx), facts(ctx)
    fields, used = [], set()
    for one in fact.fields:
        row = rows.get(f"{key}/{one.name}")
        published, draft = shown(row, one.text, drafts=False), row.draft if row else None
        used |= set(re.findall(r"\{(\w+)\}", f"{one.text} {published} {draft}"))
        fields.append({
            "name": one.name, "label": one.label, "kind": one.kind, "most": one.most, "published": published, "draft": draft,
            "original": one.text, "is_original": published == one.text,
        })  # fmt: skip
    place = place_of(ctx, key)
    return {
        "key": key, "name": fact.name, "fields": fields, "facts": {name: known[name] for name in sorted(used & known.keys())},
        "path": path_of(ctx, key), "address": place.slug if place else "",
    }  # fmt: skip


def pages_for_editing(ctx: Context) -> list[dict[str, Any]]:
    """The names of ideas and towns are texts too, so the list shows the ones of today."""
    rows = changed(ctx)
    drafts, own = [{key.rpartition("/")[0]: 0 for key in rows} for _ in range(2)]
    for key, row in rows.items():
        page_key = key.rpartition("/")[0]
        drafts[page_key] += row.draft is not None
        own[page_key] += row.published is not None
    return [
        {
            "key": key, "name": words_of(ctx, key)("name") if "name" in fact.by_name else fact.name, "path": path_of(ctx, key),
            "kind": key.partition("/")[0] if "/" in key else "page", "texts": len(fact.fields), "drafts": drafts.get(key, 0), "changed": own.get(key, 0),
        }
        for key, fact in pages(ctx).items()
    ]  # fmt: skip
