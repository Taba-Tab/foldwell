"""Every public page of the website, and the check of texts that the owner writes: no word in braces and no link leads nowhere."""

import re
from collections.abc import Mapping

from sqlalchemy import select

from app.core.settings import get_settings
from app.models import EventIdea, GuideArticle
from app.services import addresses
from app.services.catalog import load_catalog, zones
from app.services.context import Context

PAGES = ("/", "/rentals", "/event-ideas", "/areas", "/how-it-works", "/prices-and-terms", "/questions", "/contact", "/privacy")
DEMO_PAGES = ("/about-this-project",)
# Parts of the app that search engines skip. A text may lead to them all the same.
PARTS = ("/plan", "/tour", "/proof", "/portal")


def public_paths(ctx: Context) -> list[str]:
    """For the sitemap, and for the test that opens all of them."""
    catalog, paths = load_catalog(ctx), [*PAGES, *(DEMO_PAGES if get_settings().demo_mode else ())]
    for group in catalog.groups.values():
        items = [item for item in catalog.items.values() if item.group_id == group.id and item.is_active]
        if items:
            paths += [f"/rentals/{group.slug}", *(f"/rentals/{group.slug}/{item.slug}" for item in items)]
    paths += [f"/event-ideas/{slug}" for slug in ctx.db.scalars(select(EventIdea.slug).order_by(EventIdea.position))]
    paths += [f"/areas/{town.slug}" for town in zones(ctx)]
    return paths + [f"/questions/{slug}" for slug in ctx.db.scalars(select(GuideArticle.slug).order_by(GuideArticle.position))]


def mistake_in(ctx: Context, text: str, known: Mapping[str, str]) -> str:
    """What every visitor would see and only the writer can repair. Nothing when the text is fine."""
    for word in re.findall(r"\{(\w+)\}", text):
        if word not in known:
            return f"{{{word}}} stands for nothing. Please use a word from the list."
    pages: set[str] = set()
    for goal in re.findall(r"\[[^\]]+\]\(([^\s)]*)\)", text):
        if not goal.startswith("/"):
            if not goal.startswith(("https://", "mailto:", "tel:")):
                return f"The link to {goal or 'nothing'} does not work. It has to start with / for our own pages, or with https://."
            continue
        pages = pages or {*public_paths(ctx), *PARTS}
        path = re.split(r"[?#]", goal)[0].rstrip("/") or "/"
        if path not in pages and addresses.goal_of(ctx, path) is None:
            return f"There is no page at {goal}. Please check the link."
    return ""
