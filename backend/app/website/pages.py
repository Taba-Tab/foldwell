"""The public pages. They read from the company of the visitor, so the own changes of a demo owner are visible at once."""

from fastapi import APIRouter, Request, Response

from app.api.deps import PublicRead, Visitor
from app.core.errors import not_found
from app.core.settings import get_settings
from app.data.checks_by_hand import BY_HAND
from app.domain.planning.rules import KIND_NAMES
from app.services.catalog import zones
from app.services.plans import draw_event, look_at
from app.services.proof import CARDS, attack_words, records
from app.services.tour import STEPS, first_event
from app.website import data
from app.website.answers import first_answers
from app.website.view import page, site

router = APIRouter(include_in_schema=False)


# The still picture of the first screen exists for five shapes of screens. frontend/tools/pictures.ts makes them.
SHAPES = [
    ("narrow", "(max-width: 960px)"),
    ("panorama", "(min-aspect-ratio: 19/10)"),
    ("wide", "(min-aspect-ratio: 17/10)"),
    ("laptop", "(min-aspect-ratio: 29/20)"),
    ("square", "all"),
]


# Everybody whose place a visitor can take, with one sentence about what they see
DOORS = [
    ("visitor", "Visitor", "Draws events, sees prices and books.", "Visit the website"),
    ("customer", "Customer", "Ana Solis. Her wedding has grown by ten guests, and she has everything on one page.", "Open Ana’s event"),
    ("office", "Office", "Tomás Beltrán. Messages, quotes, orders, stock and three trucks.", "Open the office"),
    ("crew", "Crew", "Two people on the road. Load lists, plans and signatures, and never a price.", "Open the phone"),
    ("owner", "Owner", "Ingrid Solano. All of it, and also prices, website texts, team and reports.", "Open as owner"),
]


@router.get("/tour")
def tour(request: Request, ctx: PublicRead) -> Response:
    if not get_settings().demo_mode:
        raise not_found("page")
    return page(
        request, ctx, "tour.html", steps=STEPS, doors=DOORS, title="The two-minute tour | Foldwell",
        description="One event on its way through the whole company: drawn, booked, loaded, delivered and paid. Five people, no password.",
    )  # fmt: skip


@router.get("/proof")
def proof(request: Request, ctx: PublicRead) -> Response:
    if not get_settings().demo_mode:
        raise not_found("page")
    return page(
        request, ctx, "proof.html", entry="src/proof/proof.ts", cards=CARDS, records=records(ctx.db), message=attack_words(ctx.today), by_hand=BY_HAND,
        title="Try to break it | Foldwell",
        description="Eight attacks on a rental company, with real requests in a temporary copy: double bookings, payments that come twice, "
        "foreign orders and a message that wants to fool the assistant.",
    )  # fmt: skip


@router.get("/")
def home(request: Request, ctx: PublicRead, browser: Visitor) -> Response:
    is_tour = browser.tour == 1 and get_settings().demo_mode
    answers = first_event(ctx) if is_tour else first_answers(ctx)
    plan = look_at(ctx, draw_event(ctx, answers), ways=False)
    return page(
        request,
        ctx,
        "home.html",
        title="Foldwell, event rentals in San Diego County",
        description="Draw your event to scale, see the price and book the date. Tents, tables, chairs, floors and lights, set up in San Diego County.",
        plan=plan,
        answers=answers,
        kinds=KIND_NAMES,
        shapes=SHAPES,
        # The still pictures of the model exist for these two plans.
        still="tour" if is_tour else "first",
        data=[data.company(ctx.terms.business, zones(ctx), site())],
    )
