"""The home page: the first screen, and below it the way of the same drawing through the company."""

from dataclasses import dataclass

from fastapi import APIRouter, Request, Response

from app.api.deps import PublicRead, Visitor
from app.core.clock import day_text
from app.core.settings import get_settings
from app.domain.planning.rules import KIND_NAMES
from app.domain.prices import dollars
from app.schemas.plans import PlanOut
from app.services.catalog import load_catalog, zones
from app.services.context import Context
from app.services.plans import draw_event, look_at
from app.services.tour import first_event
from app.website import data
from app.website.answers import first_answers
from app.website.map import service_map
from app.website.offer import idea_cards, shelves
from app.website.view import drawing_of, page, site, texts

router = APIRouter(include_in_schema=False)

# The still picture of the first screen exists for five shapes of screens. frontend/tools/pictures.ts makes them.
SHAPES = [
    ("narrow", "(max-width: 960px)"),
    ("panorama", "(min-aspect-ratio: 19/10)"),
    ("wide", "(min-aspect-ratio: 17/10)"),
    ("laptop", "(min-aspect-ratio: 29/20)"),
    ("square", "all"),
]
# A longer line of the headline gets smaller letters and may break.
SHORT_LINE = 17


@dataclass(frozen=True, slots=True)
class Stamp:
    """What a department writes on the drawing before it goes on."""

    word: str
    fact: str


@dataclass(frozen=True, slots=True)
class Screen:
    """A picture of the running application, made by frontend/tools/shots/screens.shots.ts with the plan of the first screen."""

    name: str
    alt: str
    width: int
    height: int


SCREENS = {
    one.name: one
    for one in (
        Screen("contract", "First page of the contract as a PDF: the days, every piece with its price, and the total", 900, 1165),
        Screen("sign", "Last step before the payment: the name is typed, the signature is drawn, and the box for the terms is ticked", 1000, 627),
        Screen("load-list", "Load list for the truck Crease, with boxes to tick and the way each thing is packed: 12 stacks of 10 chairs", 900, 804),
        Screen("truck", "Window on the truck board: two of the three trucks can take the event, and for the smallest one it is too heavy", 1000, 1162),
        Screen("phone-plan", "Phone of the crew without a signal: the plan in feet, and a line that says how many reports wait on this phone", 640, 1385),
        Screen("phone-list", "Phone of the crew: the load list with one large box for every line", 640, 1385),
        Screen("invoice", "Final invoice as a PDF: the price, both payments, and two missing chairs as the only thing that is open", 900, 1165),
        Screen("answer", "Page of the customer after the pickup: two chairs are missing, with the price and two buttons for the answer", 912, 302),
    )
}


def stamps_of(ctx: Context, plan: PlanOut) -> list[Stamp]:
    """The numbers that every department adds. All of them come from the drawing."""
    items = load_catalog(ctx).items
    # The last stamp belongs to the pictures of the fifth step: on that wedding, two chairs did not come back.
    weight = sum(count * items[code].weight_lb for code, count in plan.counts.items())
    return [
        Stamp("Priced", dollars(plan.price.total)),
        Stamp("Signed", f"{dollars(plan.price.deposit)} paid"),
        Stamp("Loaded", f"{weight:,.0f} lb"),
        Stamp("Built", day_text(plan.delivery_day)),
        Stamp("Home again", "all but 2 chairs"),
    ]


@router.get("/")
def home(request: Request, ctx: PublicRead, browser: Visitor) -> Response:
    is_tour = browser.tour == 1 and get_settings().demo_mode
    answers = first_event(ctx) if is_tour else first_answers(ctx)
    plan = look_at(ctx, draw_event(ctx, answers), ways=False)
    t, towns = texts(request, ctx, "home"), zones(ctx)
    headline = t.lines("headline")
    return page(
        request, ctx, "home.html", t=t, headline=headline, is_long=max(map(len, headline), default=0) > SHORT_LINE,
        plan=plan, answers=answers, kinds=KIND_NAMES, shapes=SHAPES,
        # The still pictures of the model exist for these two plans.
        still="tour" if is_tour else "first",
        drawing=drawing_of(ctx, plan.document, plan.words), stamps=stamps_of(ctx, plan), screens=SCREENS,
        ideas=idea_cards(request, ctx), shelves=shelves(ctx), towns=towns, map=service_map(towns),
        data=[data.company(ctx.terms.business, towns, site())],
    )  # fmt: skip
