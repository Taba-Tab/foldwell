"""Prints the plans of all event ideas and towns as JSON, exactly as their pages show them. tools/pictures.ts makes the pictures from it."""

import json
import sys
from dataclasses import asdict

from app.core.clock import first_saturday
from app.data.places import PLACES
from app.data.website import IDEAS
from app.schemas.plans import Answers
from app.services.context import Context, work_in
from app.services.plans import draw_event
from app.services.workspaces import shared_company


def scene(ctx: Context, answers: dict[str, object]) -> dict[str, object]:
    document = draw_event(ctx, Answers.model_validate({"event_date": first_saturday(ctx.today)} | answers))
    yard = document.yard()
    return {"pieces": document.stored()["pieces"], "yard": asdict(yard) if yard else None, "ground": document.answers.ground}


def main() -> None:
    company = shared_company()
    if company is None:
        raise SystemExit("There is no demo company yet. Run: python -m scripts.build_demo")
    with work_in(company) as ctx:
        scenes = {f"ideas/{idea.code}": scene(ctx, idea.answers) for idea in IDEAS}
        scenes |= {f"areas/{place.slug}": scene(ctx, place.content["plan"] | {"zip": place.zips[0]}) for place in PLACES}
    json.dump(scenes, sys.stdout)


if __name__ == "__main__":
    main()
