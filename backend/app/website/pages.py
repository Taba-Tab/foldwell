"""The two pages around the demo: the tour and the proof page."""

from fastapi import APIRouter, Request, Response

from app.api.deps import PublicRead
from app.core.errors import not_found
from app.core.settings import get_settings
from app.data.checks_by_hand import BY_HAND
from app.services.proof import CARDS, attack_words, records
from app.services.tour import STEPS
from app.website.view import page

router = APIRouter(include_in_schema=False)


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
