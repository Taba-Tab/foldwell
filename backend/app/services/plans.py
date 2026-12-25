"""From four answers to a complete plan with price and availability, and the ways out when something is not free."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Any

from sqlalchemy import select, text

from app.core.clock import day_text
from app.core.errors import AppError, not_found
from app.core.security import new_code
from app.domain.planning.adjust import keep_and_fit
from app.domain.planning.check import Problem, check, outline, with_fixes
from app.domain.planning.layout import Drawing, NoTent, Wishes, draw
from app.domain.planning.pieces import bill
from app.domain.planning.rules import TENTS, Cover, Rules, Style
from app.domain.planning.sheet import print_scale
from app.domain.planning.words import describe, tent_words, tents_line
from app.domain.prices import ZERO
from app.domain.stock_days import Use, changes
from app.models import Plan
from app.schemas.plans import (
    Answers,
    AvailabilityOut,
    PieceModel,
    PlanDocument,
    PlanOut,
    ProblemOut,
    ShortageOut,
    VersionOut,
    WayOut,
)
from app.services.catalog import Catalog, load_catalog
from app.services.context import Context
from app.services.orders import shortage_text
from app.services.pricing import Quote, date_problem, days_of, price_out, quote_for
from app.services.stock import DayStock, Shortage, shortages, stock_between, uses_for

MOST_WAYS = 3
STYLES = (Style.SIMPLE, Style.CLASSIC, Style.FULL)


@lru_cache(maxsize=512)
def drawn(wishes: Wishes, rules: Rules, tents: tuple[tuple[str, int], ...] | None) -> Drawing:
    """The same wishes and rules always give the same drawing, so it is worked out only once."""
    return draw(wishes, rules, None if tents is None else dict(tents))


def draw_event(ctx: Context, answers: Answers, tents: dict[str, int] | None = None) -> PlanDocument:
    drawing = drawn(answers.wishes(), ctx.terms.planning, None if tents is None else tuple(sorted(tents.items())))
    return PlanDocument.of(answers, drawing.pieces, drawing.yard)


def new_guests(ctx: Context, document: PlanDocument, answers: Answers, keep: bool) -> PlanDocument:
    """Other answers for a drawing that was changed by hand: arrange everything again, or keep the layout and add what is missing."""
    if not keep:
        return draw_event(ctx, answers)
    pieces = keep_and_fit(document.drawing(), answers.wishes(), document.yard(), ctx.terms.planning, load_catalog(ctx).models)
    return PlanDocument(answers=answers, pieces=[PieceModel.of(piece) for piece in pieces], yard_x=document.yard_x, yard_y=document.yard_y, touched=True)


def plan_words(document: PlanDocument) -> dict[str, Any]:
    """A drawing in the words of the title block. Needs neither prices nor stock."""
    pieces = document.on_paper()
    width, depth = outline(pieces)
    return {
        "title": document.answers.title,
        "words": describe(pieces),
        "tent": tents_line(pieces) or {Cover.SKY: "Open sky", Cover.HALL: "In a hall"}.get(document.answers.cover, "No tent"),
        "size": f"{width:.0f} × {depth:.0f} ft",
        "scale": f"1 in = {print_scale(pieces, document.yard())} ft",
    }


def look_at(
    ctx: Context, document: PlanDocument, versions: bool = False, own: Iterable[Use] = (), ways: bool = True, discount: Decimal = ZERO,
    agreed: Mapping[str, Any] | None = None,
) -> PlanOut:  # fmt: skip
    """Price, availability, mistakes and words for one drawing. Nothing is saved or held.

    Only the office asks with a discount. For an order, `agreed` brings the prices and items that it has already agreed.
    """
    quote = quote_for(ctx, document, discount, agreed)
    return PlanOut(
        document=document.stored(),
        **plan_words(document),
        price=price_out(quote),
        availability=availability(ctx, document, quote, list(own), ways),
        delivery_day=quote.delivery_day,
        pickup_day=quote.pickup_day,
        day_problem=date_problem(ctx, document),
        problems=[ProblemOut(**{name: getattr(found, name) for name in ProblemOut.model_fields}) for found in problems(ctx, document)],
        versions=three_versions(ctx, document.answers, discount) if versions else [],
        counts=quote.counts,
    )


def problems(ctx: Context, document: PlanDocument) -> list[Problem]:
    pieces, yard, names = document.on_paper(), document.yard(), load_catalog(ctx).names
    singles = {piece.id: names[piece.size] for piece in document.pieces if piece.kind == "single"}
    return with_fixes(check(pieces, document.answers.guests, yard, ctx.terms.planning, singles), pieces, yard, ctx.terms.planning)


def three_versions(ctx: Context, answers: Answers, discount: Decimal = ZERO) -> list[VersionOut]:
    result = []
    for style in STYLES:
        document = draw_event(ctx, answers.model_copy(update={"style": style}))
        pieces = document.drawing()
        total = quote_for(ctx, document, discount).total
        result.append(VersionOut(style=style, words=describe(pieces), tent=tents_line(pieces), total=total, pieces=document.stored()["pieces"]))
    return result


# ---------------------------------------------------------------- free or not


def availability(ctx: Context, document: PlanDocument, quote: Quote, own: list[Use], ways: bool = True) -> AvailabilityOut:
    missing = shortages(ctx, quote.uses, own, document.answers.event_date)
    if not missing:
        return AvailabilityOut(free=True, message=f"Everything is free on {day_text(document.answers.event_date)}.")
    return AvailabilityOut(
        free=False,
        message=shortage_text(missing),
        shortages=[ShortageOut(**{name: getattr(shortage, name) for name in ShortageOut.model_fields}) for shortage in missing],
        ways=ways_out(ctx, document, missing) if ways else [],
    )


@dataclass(frozen=True, slots=True)
class Try:
    """A changed drawing that may solve the problem."""

    kind: str
    text: str
    button: str
    document: PlanDocument


def ways_out(ctx: Context, document: PlanDocument, missing: list[Shortage]) -> list[WayOut]:
    """Another size, another item, another day, the simple version, or without the piece. Only ways that are completely free."""
    found: list[WayOut] = []
    kinds: set[str] = set()
    for attempt in _tries(ctx, document, missing):
        if attempt.kind in kinds:
            continue
        quote = quote_for(ctx, attempt.document)
        if attempt.kind != "day" and shortages(ctx, quote.uses):
            continue
        kinds.add(attempt.kind)
        found.append(WayOut(kind=attempt.kind, text=attempt.text, button=attempt.button, total=quote.total, document=attempt.document.stored()))  # type: ignore[arg-type]
        if len(found) == MOST_WAYS:
            break
    return found


def _tries(ctx: Context, document: PlanDocument, missing: list[Shortage]) -> Iterator[Try]:
    codes = {shortage.code: shortage for shortage in missing}
    tents = [code for code in codes if code.startswith("tent-")]
    catalog = load_catalog(ctx)
    if tents:
        yield from _other_tents(ctx, document, codes)
    others = [code for code in codes if code not in tents]
    if others:
        yield from _other_items(document, others, catalog)
    yield from _other_day(ctx, document)
    if document.answers.style != Style.SIMPLE:
        yield from _simple(ctx, document)
    if others and not tents:
        yield from _without(document, others, catalog)


def _free_numbers(ctx: Context, codes: Iterable[str], document: PlanDocument) -> dict[str, int]:
    """How many of each item are free on all days that the order would need them."""
    delivery, pickup = days_of(document)
    uses = uses_for(ctx, dict.fromkeys(codes, 1), delivery, pickup)
    catalog = load_catalog(ctx)
    stock = stock_between(ctx, [use.item_id for use in uses], delivery, max(use.last_day for use in uses))
    return {
        catalog.by_id[use.item_id].code: max(0, min(stock[(use.item_id, delivery + timedelta(days=i))].free for i in range((use.last_day - delivery).days + 1)))
        for use in uses
    }


def _other_tents(ctx: Context, document: PlanDocument, missing: dict[str, Shortage]) -> Iterator[Try]:
    free = _free_numbers(ctx, [f"tent-{size}" for size in TENTS], document)
    try:
        other = draw_event(ctx, document.answers, {size: free[f"tent-{size}"] for size in TENTS})
    except NoTent:
        return
    sizes = [piece.size for piece in other.pieces if piece.kind == "tent"]
    if not sizes or sorted(sizes) == sorted(piece.size for piece in document.pieces if piece.kind == "tent"):
        return
    if len(set(sizes)) == 1 and len(sizes) > 1:
        words = f"{('Two', 'Three')[len(sizes) - 2]} {tent_words(sizes[0]).replace(' ft', '')} tents"
        yield Try("size", f"{words} are free and fit your guests.", f"Use {words.lower()}", other)
    elif len(sizes) == 1:
        yield Try("size", f"The {tent_words(sizes[0]).replace(' ft', '')} tent is free and fits your guests.", f"Use the {tent_words(sizes[0])} tent", other)
    else:
        words = " and ".join(f"a {tent_words(size).replace(' ft', '')}" for size in sizes)
        yield Try("size", f"{words[0].upper()}{words[1:]} tent are free and fit your guests.", "Use these tents", other)


def _swap(pieces: list[PieceModel], old: str, new: str) -> list[PieceModel]:
    """The same drawing with another chair, cloth or single piece."""
    names = ("chair", "cloth", "size")
    return [piece.model_copy(update={name: new for name in names if getattr(piece, name) == old}) for piece in pieces]


def _other_items(document: PlanDocument, codes: list[str], catalog: Catalog) -> Iterator[Try]:
    counts = bill(document.drawing())
    for code in codes:
        for other in catalog.items[code].substitutes:
            if other not in catalog.items or not catalog.items[other].is_active:
                continue
            pieces = _swap(document.pieces, code, other)
            changed = document.model_copy(update={"pieces": pieces})
            if bill(changed.drawing()).get(other, 0) >= counts[code]:
                name = catalog.names[other]
                yield Try("item", f"{name}: {counts[code]} are free.", f"Take {name[0].lower()}{name[1:]}", changed)


def _other_day(ctx: Context, document: PlanDocument) -> Iterator[Try]:
    """The same plan on the nearest free day. First the same weekday in other weeks, then the days beside it."""
    answers, quote = document.answers, quote_for(ctx, document)
    offsets = [7, -7, 14, -14, 1, -1, 21, -21, 28]
    earliest = ctx.today + timedelta(days=2)
    first, last = min(use.first_day for use in quote.uses), max(use.last_day for use in quote.uses)
    stock = stock_between(ctx, [use.item_id for use in quote.uses], first + timedelta(days=min(offsets)), last + timedelta(days=max(offsets)))
    for offset in offsets:
        shift = timedelta(days=offset)
        if first + shift < earliest or not _fits(stock, quote.uses, shift):
            continue
        moved = answers.model_copy(
            update={
                "event_date": answers.event_date + shift,
                "delivery_day": answers.delivery_day and answers.delivery_day + shift,
                "pickup_day": answers.pickup_day and answers.pickup_day + shift,
            }
        )
        day = day_text(moved.event_date)
        yield Try("day", f"The same plan is free on {day}.", f"Move to {day}", document.model_copy(update={"answers": moved}))
        return


def _fits(stock: dict[tuple[int, date], DayStock], uses: list[Use], shift: timedelta) -> bool:
    moved = [replace(use, first_day=use.first_day + shift, last_day=use.last_day + shift) for use in uses]
    return all(stock[key].free >= wanted for key, wanted in changes([], moved).items())


def _simple(ctx: Context, document: PlanDocument) -> Iterator[Try]:
    simple = draw_event(ctx, document.answers.model_copy(update={"style": Style.SIMPLE}))
    yield Try("style", "The simple version sits a little closer and is free.", "Take the simple version", simple)


OPTIONAL = {"heater", "umbrella", "fan", "shade-sail", "sofa", "armchair", "table-coffee", "uplight", "lantern-set", "stool-bar"}
OPTIONAL_KINDS = {"stage": "the stage", "lounge": "the sofa corner", "light-frame": "the light strings", "dj": "the DJ table"}


def _without(document: PlanDocument, codes: list[str], catalog: Catalog) -> Iterator[Try]:
    """Leaves out a piece that the event can do without."""
    for code in codes:
        kept, left_out = [], ""
        for piece in document.pieces:
            if code in bill([piece.piece()]) and (piece.kind in OPTIONAL_KINDS or (piece.kind == "single" and code in OPTIONAL)):
                left_out = OPTIONAL_KINDS.get(piece.kind) or f"the {catalog.names[code].lower()}"
                continue
            kept.append(piece)
        if left_out:
            yield Try("without", f"Without {left_out}, everything else is free.", f"Leave out {left_out}", document.model_copy(update={"pieces": kept}))


# ---------------------------------------------------------------- saved plans


def save_plan(ctx: Context, document: PlanDocument, name: str, code: str = "", version: int = 0) -> Plan:
    """Saves a new plan, or the next version of one. The code in its link cannot be guessed."""
    load_catalog(ctx).count(document)
    if not code:
        name = name or document.answers.title
        plan = Plan(workspace_id=ctx.workspace_id, code=new_code(), name=name, document=document.stored(), created_at=ctx.now, updated_at=ctx.now)
        ctx.db.add(plan)
        ctx.db.flush()
        return plan
    found = ctx.db.scalar(select(Plan).where(Plan.code == code).with_for_update())
    if found is None:
        raise not_found("plan")
    if version and found.version != version:
        message = "This plan was changed on another device. Open the newer version, or save yours as a new plan."
        raise AppError(409, "changed_meanwhile", message, version=found.version)
    found.document, found.name, found.updated_at, found.version = document.stored(), name or found.name, ctx.now, found.version + 1
    ctx.db.flush()
    return found


def plan_by_code(ctx: Context, code: str) -> Plan | None:
    return ctx.db.scalar(select(Plan).where(Plan.code == code))


def company_of_plan(ctx: Context, code: str) -> Any:
    """A shared plan can live in the private copy of another visitor. Whoever knows the long code may see it."""
    return ctx.db.scalar(text("SELECT company_of_plan(:code)"), {"code": code})
