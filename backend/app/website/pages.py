"""The public pages. They read from the company of the visitor, so the own changes of a demo owner are visible at once."""

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Request, Response

from app.api.deps import PublicRead
from app.domain.planning.rules import KIND_NAMES
from app.schemas.plans import Answers
from app.services.context import Context
from app.services.plans import draw_event, look_at
from app.website.view import page

router = APIRouter(include_in_schema=False)


# The still picture of the first screen exists for five shapes of screens. frontend/tools/pictures.ts makes them.
SHAPES = [
    ("narrow", "(max-width: 960px)"),
    ("panorama", "(min-aspect-ratio: 19/10)"),
    ("wide", "(min-aspect-ratio: 17/10)"),
    ("laptop", "(min-aspect-ratio: 29/20)"),
    ("square", "all"),
]


def first_saturday(today: date) -> date:
    """The day that is already filled in: a Saturday about six months ahead."""
    later = today + timedelta(days=182)
    return later + timedelta(days=(5 - later.weekday()) % 7)


def first_plan(ctx: Context, **changes: Any) -> Answers:
    return Answers.model_validate({"event_date": first_saturday(ctx.today)} | changes)


@router.get("/")
def home(request: Request, ctx: PublicRead) -> Response:
    answers = first_plan(ctx)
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
    )
