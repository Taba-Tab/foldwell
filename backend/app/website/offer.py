"""What the company offers: rental items, event ideas and towns. Each of these pages has an address that the owner may change."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from markupsafe import Markup
from sqlalchemy import select

from app.api.deps import PublicRead
from app.core.clock import first_saturday
from app.core.errors import not_found
from app.data.places import PLACES
from app.domain.planning.rules import FEWEST_GUESTS, KIND_NAMES, MOST_GUESTS
from app.domain.planning.sheet import symbol_svg
from app.domain.prices import dollars
from app.models import EventIdea, Item, ItemGroup, Zone
from app.schemas.plans import PlanOut
from app.services.addresses import goal_of
from app.services.catalog import load_catalog, zones
from app.services.context import Context
from app.services.page_texts import Words
from app.services.plans import draw_event, look_at
from app.services.shop import FreeDay, TentRow, free_weeks, goes_with, need, tent_table
from app.website import data
from app.website.answers import first_answers
from app.website.map import service_map
from app.website.pictures import PORTRAIT, TYPICAL, Picture, picture_of_item, picture_of_page
from app.website.view import drawing_of, page, site, texts

router = APIRouter(include_in_schema=False)
FIRST_TOWNS = {place.slug for place in PLACES}


def moved(ctx: Context, path: str) -> Response:
    """No page has this address today. It may be the old address of a page that the owner has renamed."""
    goal = goal_of(ctx, path)
    if goal is None:
        raise not_found("page")
    return RedirectResponse(goal, 301)


# ---------------------------------------------------------------- rental items


@dataclass(frozen=True, slots=True)
class Card:
    """An item as it appears in a list."""

    item: Item
    path: str
    picture: Picture | None
    # From above, for items without a picture
    drawing: Markup


@dataclass(frozen=True, slots=True)
class Shelf:
    """A group with its items and the cheapest one, because a "from" price has to say what it is for."""

    group: ItemGroup
    path: str
    cards: list[Card]
    cheapest: Item
    picture: Picture | None
    symbol: Markup


def card_of(ctx: Context, item: Item) -> Card:
    catalog = load_catalog(ctx)
    drawing = Markup(symbol_svg(catalog.model_of(item.code)))  # noqa: S704
    return Card(item, f"/rentals/{catalog.group_of(item).slug}/{item.slug}", picture_of_item(item), drawing)


def shelves(ctx: Context) -> list[Shelf]:
    """All groups that have something to rent."""
    catalog = load_catalog(ctx)
    found = []
    for group in catalog.groups.values():
        items = [item for item in catalog.items.values() if item.group_id == group.id and item.is_active]
        if not items:
            continue
        typical = next((item for item in items if item.code == TYPICAL.get(group.code)), items[0])
        drawing = Markup(symbol_svg(catalog.model_of(typical.code)))  # noqa: S704
        # "Tents from $38" would be true for a side wall only, and nobody would believe it.
        cheapest = min((item for item in items if group.code != "tents" or item.code.startswith("tent-")), key=lambda item: item.price, default=items[0])
        found.append(Shelf(group, f"/rentals/{group.slug}", [card_of(ctx, item) for item in items], cheapest, picture_of_item(typical), drawing))
    return found


def unit_of(size_text: str) -> str:
    """People say "60 inch table" and "40 by 60 ft tent". The words of the item tell which one is usual."""
    found = re.search(r"\d (in|ft)\b", size_text)
    return found.group(1) if found else "in"


@router.get("/rentals")
def rentals(request: Request, ctx: PublicRead) -> Response:
    return page(request, ctx, "rentals.html", t=texts(request, ctx, "rentals"), shelves=shelves(ctx), portrait=PORTRAIT, crumbs=[("Rentals", "/rentals")])


@router.get("/rentals/{group}")
def rental_group(group: str, request: Request, ctx: PublicRead) -> Response:
    shelf = next((one for one in shelves(ctx) if one.group.slug == group), None)
    if shelf is None:
        return moved(ctx, f"/rentals/{group}")
    name = shelf.group.name
    return page(
        request, ctx, "group.html", shelf=shelf, others=[one for one in shelves(ctx) if one.path != shelf.path],
        tents=tents_and_paths(ctx) if shelf.group.code == "tents" else [], share=share_of(shelf.picture),
        title=f"{name} to rent in San Diego | Foldwell", crumbs=[("Rentals", "/rentals"), (name, shelf.path)],
        description=f"{shelf.group.summary} {len(shelf.cards)} kinds with size, price and the number we own.",
    )  # fmt: skip


def tents_and_paths(ctx: Context) -> list[tuple[TentRow, str]]:
    return [(row, card_of(ctx, row.item).path) for row in tent_table(ctx)]


def share_of(picture: Picture | None) -> str:
    return picture.share if picture else ""


def next_saturday(weeks: Iterable[list[FreeDay]]) -> FreeDay | None:
    """The first Saturday on which at least one piece is free."""
    return next((week[5] for week in weeks if week[5].free > 0 and not week[5].is_past), None)


@router.get("/rentals/{group}/{slug}")
def rental_item(group: str, slug: str, request: Request, ctx: PublicRead) -> Response:
    catalog = load_catalog(ctx)
    item = next((one for one in catalog.items.values() if one.slug == slug and one.is_active and catalog.group_of(one).slug == group), None)
    if item is None:
        return moved(ctx, f"/rentals/{group}/{slug}")
    shelf, card = catalog.group_of(item), card_of(ctx, item)
    asked = request.query_params.get("guests", "")
    guests = min(max(int(asked), FEWEST_GUESTS), MOST_GUESTS) if asked.isdigit() and len(asked) < 6 else 120
    weeks, share, count = free_weeks(ctx, item), share_of(card.picture), need(ctx, item, guests)
    return page(
        request, ctx, "item.html", item=item, card=card, shelf=shelf, guests=guests, need=count, weeks=weeks, saturday=next_saturday(weeks),
        need_path=card_of(ctx, count.other).path if count.other else "", kind_name=KIND_NAMES[count.kind].lower(), rules=ctx.terms.prices,
        others=[card_of(ctx, one) for one in goes_with(ctx, item)], tents=tents_and_paths(ctx) if item.code.startswith("tent-") else [],
        symbol=Markup(symbol_svg(catalog.model_of(item.code), (float(item.width_ft), float(item.depth_ft)), unit_of(item.size_text))),  # noqa: S704
        title=f"{item.name} to rent, {dollars(item.price)} | Foldwell", share=share,
        description=f"{item.summary} {item.size_text}. We own {item.owned} and bring them to you in San Diego County.",
        crumbs=[("Rentals", "/rentals"), (shelf.name, f"/rentals/{shelf.slug}"), (item.name, card.path)],
        data=[data.product(item, shelf.name, card.path, share, site())],
    )  # fmt: skip


# ---------------------------------------------------------------- event ideas


@dataclass(frozen=True, slots=True)
class IdeaCard:
    idea: EventIdea
    path: str
    t: Words
    plan: PlanOut
    picture: Picture

    @property
    def tents(self) -> str:
        """ "40 × 60 ft tent", "two 30 × 60 ft tents" """
        count = sum(piece["kind"] == "tent" for piece in self.plan.document["pieces"])
        return f"{self.plan.tent} {'tent' if count == 1 else 'tents'}" if count else self.plan.tent.lower()


def idea_card(request: Request, ctx: Context, idea: EventIdea, day: date) -> IdeaCard:
    """An idea with its real price of today, for a Saturday in about six months."""
    t = texts(request, ctx, f"idea/{idea.code}")
    plan = look_at(ctx, draw_event(ctx, first_answers(ctx, **idea.answers | {"event_date": day})), ways=False)
    alt = f"Paper model of the plan: {plan.words}"
    return IdeaCard(idea, f"/event-ideas/{idea.slug}", t, plan, picture_of_page(t, "ideas", idea.code, alt))


def idea_cards(request: Request, ctx: Context) -> list[IdeaCard]:
    day = first_saturday(ctx.today)
    return [idea_card(request, ctx, idea, day) for idea in ctx.db.scalars(select(EventIdea).order_by(EventIdea.position))]


@router.get("/event-ideas")
def event_ideas(request: Request, ctx: PublicRead) -> Response:
    crumbs = [("Event ideas", "/event-ideas")]
    return page(request, ctx, "ideas.html", t=texts(request, ctx, "event-ideas"), cards=idea_cards(request, ctx), crumbs=crumbs)


@router.get("/event-ideas/{slug}")
def event_idea(slug: str, request: Request, ctx: PublicRead) -> Response:
    ideas = list(ctx.db.scalars(select(EventIdea).order_by(EventIdea.position)))
    idea = next((one for one in ideas if one.slug == slug), None)
    if idea is None:
        return moved(ctx, f"/event-ideas/{slug}")
    card = idea_card(request, ctx, idea, first_saturday(ctx.today))
    document = card.plan.document
    return page(
        request, ctx, "idea.html", t=card.t, card=card, plan=card.plan, answers=first_answers(ctx, **document["answers"]),
        others=[(f"/event-ideas/{one.slug}", texts(request, ctx, f"idea/{one.code}")("name")) for one in ideas if one.id != idea.id],
        drawing=drawing_of(document, card.plan.words), share=card.picture.share, crumbs=[("Event ideas", "/event-ideas"), (card.t("name"), card.path)],
    )  # fmt: skip


# ---------------------------------------------------------------- towns


@router.get("/areas")
def areas(request: Request, ctx: PublicRead) -> Response:
    towns = zones(ctx)
    words = {town.id: texts(request, ctx, f"area/{town.code}")("summary") for town in towns}
    crumbs = [("Service area", "/areas")]
    return page(request, ctx, "areas.html", t=texts(request, ctx, "areas"), towns=towns, words=words, map=service_map(towns), crumbs=crumbs)


@router.get("/areas/{slug}")
def area(slug: str, request: Request, ctx: PublicRead) -> Response:
    towns = zones(ctx)
    town = next((one for one in towns if one.slug == slug), None)
    if town is None:
        # We do not drive there any more. The list says where we still go.
        was_here = ctx.db.scalar(select(Zone.id).where(Zone.slug == slug))
        return RedirectResponse("/areas", 302) if was_here else moved(ctx, f"/areas/{slug}")
    t = texts(request, ctx, f"area/{town.code}")
    answers = first_answers(ctx, **town.plan | {"zip": town.zips[0]})
    plan = look_at(ctx, draw_event(ctx, answers), ways=False)
    # The still pictures are made for the first towns. An added town shows the garden wedding, which is its example too.
    folder, picture = ("areas", town.code) if town.code in FIRST_TOWNS else ("ideas", "wedding")
    seen = picture_of_page(t, folder, picture, f"Paper model of the plan for {town.name}: {plan.words}")
    return page(
        request, ctx, "area.html", t=t, town=town, plan=plan, answers=answers, drawing=drawing_of(plan.document, plan.words), seen=seen,
        share=seen.share, map=service_map(towns, town.code),
        others=[one for one in towns if one.id != town.id], crumbs=[("Service area", "/areas"), (town.name, f"/areas/{town.slug}")],
    )  # fmt: skip
