"""The four answers in an address, for example /plan?kind=garden-wedding&guests=80. Home and planner read them."""

from typing import Any

from fastapi import Request
from pydantic import ValidationError

from app.core.clock import first_saturday
from app.schemas.plans import Answers
from app.services.context import Context

# The names in the address, and the answers they stand for
ASKED = {name: name for name in ("kind", "guests", "zip", "style", "cover", "seating", "ground")} | {"date": "event_date"}


def first_answers(ctx: Context, **changes: Any) -> Answers:
    """What is filled in for somebody who has not said anything yet: a garden wedding on a Saturday in about six months."""
    return Answers.model_validate({"event_date": first_saturday(ctx.today)} | changes)


def asked(ctx: Context, request: Request) -> Answers:
    """The answers in the address. Anything that makes no sense is replaced by the normal answer, so a link never breaks."""
    given = {ASKED[key]: value for key, value in request.query_params.items() if key in ASKED and value}
    while True:
        try:
            answers = first_answers(ctx, **given)
        except ValidationError as error:
            wrong = {str(problem["loc"][0]) for problem in error.errors() if problem["loc"]}
            if not wrong & given.keys():
                return first_answers(ctx)
            given = {name: value for name, value in given.items() if name not in wrong}
            continue
        return answers if answers.event_date > ctx.today else answers.model_copy(update={"event_date": first_answers(ctx).event_date})
