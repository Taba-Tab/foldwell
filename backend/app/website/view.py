"""Turns templates into pages. Every public page is complete HTML from the server."""

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

from app.core.clock import MONTHS, clock_text, day_text, local
from app.core.settings import get_settings
from app.domain.planning.sheet import svg
from app.domain.prices import dollars, percent
from app.models import MemberRole
from app.schemas.plans import PlanDocument
from app.services.company_settings import Business
from app.services.context import Context
from app.services.page_texts import Words, plain_dollars, words_of
from app.services.tour import strip
from app.website import data
from app.website.markup import formatted

FOLDER = Path(__file__).parent / "templates"
TEMPLATES = Environment(loader=FileSystemLoader(FOLDER), autoescape=True, undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)


def safe_json(value: Any) -> Markup:
    """JSON inside of a page. No sign in it can end the attribute or the script around it."""
    text = json.dumps(value, default=str)
    for sign in "<>&'":
        text = text.replace(sign, f"\\u{ord(sign):04x}")
    return Markup(text)  # noqa: S704


def big_price(amount: Any) -> Markup:
    """The large price of the title block: the cents are smaller, like on a price tag."""
    whole, _, cents = dollars(amount).partition(".")
    return Markup("{}<small>.{}</small>").format(whole, cents) if cents else Markup("{}").format(whole)


def breakable(name: str) -> Markup:
    """A long name from the code may begin a new line after an underscore or a slash, and not in the middle of a word."""
    return Markup("<wbr>").join(re.split(r"(?<=[_/])", name))


TEMPLATES.filters |= {
    "breakable": breakable,
    "big_price": big_price,
    "dollars": dollars,
    # $140 instead of $140.00, for prices that the company has set itself
    "short_price": plain_dollars,
    "percent": percent,
    "formatted": formatted,
    "day": day_text,
    # Long names of months do not fit into the title block.
    "cell_day": lambda day: re.sub(r"[A-Z][a-z]{5,}", lambda month: month[0][:3], day_text(day)),
    "long_day": lambda day: day_text(day, year=True),
    "month_day": lambda day: f"{MONTHS[day.month - 1]} {day.day}",
    "moment": lambda at: f"{day_text(local(at).date())}, {clock_text(local(at).hour * 60 + local(at).minute)}",
    "json": safe_json,
}


@lru_cache(maxsize=2)
def read_manifest(path: Path, _changed: float) -> dict[str, Any]:
    files: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return files


def manifest() -> dict[str, Any]:
    """The list of built files that Vite writes. A new build is noticed without a restart."""
    path = get_settings().frontend_dist / ".vite" / "manifest.json"
    return read_manifest(path, path.stat().st_mtime) if path.exists() else {}


# Every page needs these two at once. All others wait until a letter needs them.
FIRST_FONTS = re.compile(r"/(headline-latin(?!-ext)|hanken-grotesk-latin-wght-normal)-[^/]+\.woff2$")


def assets(entry: str) -> dict[str, list[str]]:
    """Scripts and styles of one entry, for example "src/site/site.ts"."""
    dev = get_settings().vite_dev_url
    if dev:
        return {"scripts": [f"{dev}/@vite/client", f"{dev}/{entry}"], "styles": [], "preload": [], "fonts": []}
    files = manifest()
    if entry not in files:
        return {"scripts": [], "styles": [], "preload": [], "fonts": []}
    styles: dict[str, None] = {}
    preload: list[str] = []
    fonts: dict[str, None] = {}

    def follow(name: str) -> None:
        # Shared styles come first, so that the styles of one page can build on them.
        for other in files[name].get("imports", []):
            if f"/{files[other]['file']}" not in preload:
                preload.append(f"/{files[other]['file']}")
                follow(other)
        for css in files[name].get("css", []):
            styles[f"/{css}"] = None
        for file in files[name].get("assets", []):
            if FIRST_FONTS.search(file):
                fonts[f"/{file}"] = None

    follow(entry)
    return {"scripts": [f"/{files[entry]['file']}"], "styles": list(styles), "preload": preload, "fonts": list(fonts)}


NAVIGATION = [
    ("/rentals", "Rentals"),
    ("/event-ideas", "Event ideas"),
    ("/areas", "Service area"),
    ("/prices-and-terms", "Prices"),
    ("/how-it-works", "How it works"),
    ("/questions", "Questions"),
]


DEMO_ROLES = [("visitor", "Visitor"), ("customer", "Customer"), ("office", "Office"), ("crew", "Crew"), ("owner", "Owner")]


def drawing_of(document: dict[str, Any], words: str) -> Markup:
    """The plan from above. It contains numbers and one text, and svg() has made this text harmless."""
    plan = PlanDocument.model_validate(document)
    return Markup(svg(plan.on_paper(), plan.yard(), words))  # noqa: S704


def site() -> str:
    """The address of the website without a slash at the end."""
    return get_settings().site_url.rstrip("/")


def on_this_site(address: str) -> str:
    """Our own pages open under the name that the visitor uses, so the session stays valid. Other addresses stay as they are."""
    return address.removeprefix(site()) or "/"


def base(request: Request, business: Business, entry: str) -> dict[str, Any]:
    settings, browser = get_settings(), getattr(request.state, "browser", None)
    return {
        "path": request.url.path,
        "site_url": site(),
        "business": business,
        "phone_link": "tel:+1" + "".join(filter(str.isdigit, business.phone)),
        "navigation": NAVIGATION,
        "assets": assets(entry),
        "demo": settings.demo_mode,
        "listed": settings.list_in_search,
        "csrf": browser.csrf_token if browser else "",
        "is_copy": bool(browser and browser.company.is_copy),
        "role": (browser.role or ("customer" if browser.customer_id else "visitor")) if browser else "visitor",
        "demo_roles": DEMO_ROLES,
        "tour": None,
        "mode": "evening" if request.cookies.get("light") == "evening" else "day",
        "year": date.today().year,
    }


def texts(request: Request, ctx: Context, key: str) -> Words:
    """The words of a page. With ?preview=1 the owner sees the drafts too. For everybody else the sign means nothing."""
    browser = getattr(request.state, "browser", None)
    return words_of(ctx, key, request.query_params.get("preview") == "1" and browser is not None and browser.role == MemberRole.OWNER)


# What every page may say about itself, and what counts when it does not
NORMAL: dict[str, Any] = {"title": "", "description": "", "share": "", "manifest": "", "crumbs": [], "data": [], "is_preview": False, "page_key": ""}


def page(request: Request, ctx: Context, template: str, *, entry: str = "src/site/site.ts", status: int = 200, **values: Any) -> HTMLResponse:
    facts = base(request, ctx.terms.business, entry) | NORMAL
    words: Words | None = values.get("t")
    if words:
        facts |= {"title": words("title"), "description": words("description"), "is_preview": words.has_drafts, "page_key": words.key}
    if values.get("crumbs"):
        values["crumbs"] = [("Home", "/"), *values["crumbs"]]
        values["data"] = [*values.get("data", []), data.breadcrumbs(values["crumbs"], facts["site_url"])]
    browser = getattr(request.state, "browser", None)
    if browser and "tour" not in values and get_settings().demo_mode:
        facts["tour"] = strip(ctx, browser, request.url.path)
    return HTMLResponse(TEMPLATES.get_template(template).render(facts | values), status)


def error_page(request: Request, status: int, message: str, number: str) -> str:
    """Works without the database, because the database may be the problem."""
    titles = {404: "This page is not on the plan.", 503: "Back in a moment."}
    facts = base(request, Business(), "src/site/site.ts") | NORMAL
    facts |= {"title": titles.get(status, "That did not work."), "status": status, "message": message, "number": number}
    facts["again"] = request.method == "GET" and status >= 500
    return TEMPLATES.get_template("error.html").render(facts)


def built_files(entry: str) -> list[str]:
    """Everything that one part needs to start: scripts, styles, fonts and pictures. The phone of the crew keeps these files."""
    files = manifest()
    found: dict[str, None] = {}

    def follow(name: str) -> None:
        chunk = files[name]
        if chunk["file"] in found:
            return
        for file in (chunk["file"], *chunk.get("css", []), *chunk.get("assets", [])):
            found[file] = None
        for other in (*chunk.get("imports", []), *chunk.get("dynamicImports", [])):
            follow(other)

    if entry in files:
        follow(entry)
    # The fonts come in parts for many languages. The names of people and places here need the Latin ones only.
    return [f"/{file}" for file in found if not file.endswith(".woff2") or "latin" in file]
