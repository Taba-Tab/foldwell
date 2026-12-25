"""How the company works: steps, prices, terms, questions, contact, privacy and the page about this project. And what search engines read."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select

from app.api.deps import PublicRead, SavingForm, limited
from app.core.clock import DAYS, MONTHS, first_saturday
from app.core.settings import get_settings
from app.data.guide import TOPICS
from app.data.terms import PERMIT_PAGE, permit_note, terms_for
from app.domain.orders import balance_due_on, cancellation
from app.domain.planning.rules import KIND_NAMES, MOST_GUESTS, TENTS
from app.domain.prices import cents, usual_days
from app.models import EventIdea, GuideArticle
from app.schemas.orders import InquiryIn
from app.services import guide, help
from app.services.catalog import load_catalog, zones
from app.services.context import Context
from app.services.inbox import receive
from app.services.plans import draw_event, look_at, plan_words
from app.website import data
from app.website.answers import first_answers
from app.website.offer import moved, shelves
from app.website.view import drawing_of, page, site, texts

router = APIRouter(include_in_schema=False)


# ---------------------------------------------------------------- the life of one event


@dataclass(frozen=True, slots=True)
class Moment:
    """A picture of the garden wedding that fills one step from edge to edge. See life() in frontend/tools/pictures.ts."""

    name: str
    alt: str
    is_night: bool = False


MOMENTS = {
    5: Moment(
        "day-building",
        "The garden wedding while our crew builds it: one half of the striped tent already stands as folded paper, the other half is still a line drawing.",
    ),
    6: Moment(
        "evening-party", "The same garden wedding in the evening: the finished tent glows from inside, and people dance below light strings.", is_night=True
    ),
}


@dataclass(frozen=True, slots=True)
class Step:
    """One stroke on the measuring line: the day in large letters and some words below it."""

    large: str
    small: str
    # The days until the next step, when nothing happens for a long time
    days: int = 0


def steps_of(ctx: Context) -> list[Step]:
    """The eight steps with the real days of an event on a Saturday in about six months."""
    today, event = ctx.today, first_saturday(ctx.today)
    delivery, pickup = usual_days(event)
    due = balance_due_on(delivery, ctx.terms.booking.balance_due_days)

    def on(day: date) -> Step:
        return Step(short_day(day), DAYS[day.weekday()])

    return [
        Step("Today", short_day(today)), Step("Today", "ten minutes later"), Step("Any day", f"until {short_day(due)}", (due - today).days),
        on(due), on(delivery), on(event), on(pickup), on(pickup + timedelta(days=2)),
    ]  # fmt: skip


def short_day(day: date) -> str:
    return f"{MONTHS[day.month - 1]} {day.day}"


@router.get("/how-it-works")
def how_it_works(request: Request, ctx: PublicRead) -> Response:
    """The garden wedding three times: as a drawing, half unfolded while we build, and in the evening when it is full of people."""
    plan = draw_event(ctx, first_answers(ctx))
    return page(
        request, ctx, "how.html", t=texts(request, ctx, "how-it-works"), steps=steps_of(ctx), moments=MOMENTS,
        drawing=drawing_of(ctx, plan.stored(), plan_words(plan)["words"]), crumbs=[("How it works", "/how-it-works")],
    )  # fmt: skip


# ---------------------------------------------------------------- prices and terms


@dataclass(frozen=True, slots=True)
class Refund:
    """What comes back when the example is cancelled in one of the three parts of the time."""

    words: str
    refund: Decimal
    # The last day of this part, and how many days before the event that is
    until: date | None = None
    days: int = 0


@router.get("/prices-and-terms")
def prices_and_terms(request: Request, ctx: PublicRead) -> Response:
    catalog, terms, event = load_catalog(ctx), ctx.terms, first_saturday(ctx.today)
    tent, table, chair = (catalog.items[code] for code in ("tent-40x60", "table-round-60", "chair-resin"))
    plan = look_at(ctx, draw_event(ctx, first_answers(ctx)), ways=False)
    delivery, pickup = usual_days(event)
    full, half, deposit = terms.cancel.full_refund_days, terms.cancel.half_deposit_days, plan.price.deposit

    def cancelled(words: str, days_left: int, until: date | None = None) -> Refund:
        found = cancellation(plan.price.total, deposit, terms.booking.deposit_percent, days_left, terms.cancel)
        return Refund(words, found.refund, until, days_left if until else 0)

    width, depth = TENTS["40x60"]
    return page(
        request, ctx, "prices.html", t=texts(request, ctx, "prices-and-terms"), rules=terms.prices, booking=terms.booking, cancel=terms.cancel, plan=plan,
        tent=tent, extra_days=[cents(tent.price * (100 + further * terms.prices.extra_day_percent) / 100) for further in range(3)],
        weekday_price=cents(tent.price * (100 - terms.prices.weekday_percent) / 100), weights=cents(terms.prices.weights_per_sqft * width * depth),
        table=table, chair=chair,
        towns=zones(ctx), event=event, due=balance_due_on(delivery, terms.booking.balance_due_days),
        refunds=[
            cancelled("Everything comes back", full, event - timedelta(days=full)),
            cancelled("Half of the deposit comes back", half, event - timedelta(days=half)),
            cancelled("Nothing comes back", half - 1),
        ],
        sections=terms_for(terms, event, delivery, pickup, width * depth, False), permit=permit_note(width * depth), permit_page=PERMIT_PAGE,
        crumbs=[("Prices and terms", "/prices-and-terms")],
    )  # fmt: skip


# ---------------------------------------------------------------- questions


def questions_page(request: Request, ctx: Context, found: help.Help | None, status: int = 200, **more: Any) -> Response:
    articles = [(article, guide.body_of(ctx, article)) for article in guide.articles(ctx)]
    values: dict[str, Any] = {
        "values": {}, "problems": {}, "is_sent": request.query_params.get("sent") == "1", "thanks": texts(request, ctx, "contact"),
        "numbers": {article.slug: number for number, article in enumerate(found.articles, 1)} if found else {},
    }  # fmt: skip
    return page(
        request, ctx, "questions.html", status=status, t=texts(request, ctx, "questions"), found=found, topics=by_topic(articles),
        bodies={article.slug: body for article, body in articles}, crumbs=[("Questions", "/questions")], data=[data.questions(articles)], **(values | more),
    )  # fmt: skip


def by_topic(articles: Iterable[tuple[GuideArticle, str]]) -> dict[str, list[tuple[GuideArticle, str]]]:
    """In the order of the guide. A topic that the owner has added comes at the end."""
    topics: dict[str, list[tuple[GuideArticle, str]]] = {name: [] for name in TOPICS}
    for article, body in articles:
        topics.setdefault(article.topic, []).append((article, body))
    return {name: found for name, found in topics.items() if found}


@router.get("/questions")
def questions(request: Request, ctx: PublicRead) -> Response:
    """`?q=` searches without saving anything, so it also works without JavaScript. `?answer=` shows a question that was kept."""
    asked, code = request.query_params.get("q", "").strip()[:600], request.query_params.get("answer", "")
    question = help.question_by_code(ctx, code) if code else None
    return questions_page(request, ctx, help.shown(ctx, question) if question else help.look_up(ctx, asked) if len(asked) > 2 else None)


@router.post("/questions", dependencies=[limited("message", lambda: get_settings().limit_messages)])
def pass_question_on(
    request: Request, ctx: SavingForm, question: Annotated[str, Form()] = "", name: Annotated[str, Form()] = "", email: Annotated[str, Form()] = "",
    code: Annotated[str, Form()] = "",
) -> Response:  # fmt: skip
    """The guide was no help, so a person gets the question."""
    asked = help.question_by_code(ctx, code) if code else None
    checked, problems = checked_message({"text": question, "name": name, "email": email})
    if checked is None:
        found = help.shown(ctx, asked) if asked else help.look_up(ctx, question[:600])
        return questions_page(request, ctx, found, 422, values={"question": question, "name": name, "email": email}, problems=problems)
    help.pass_on(ctx, checked.text, checked.name, checked.email, asked)
    return RedirectResponse("/questions?sent=1", 303)


@router.get("/questions/{slug}")
def article(slug: str, request: Request, ctx: PublicRead) -> Response:
    found = guide.article_by_slug(ctx, slug)
    if found is None:
        return moved(ctx, f"/questions/{slug}")
    body = guide.body_of(ctx, found)
    others = [one for one in guide.articles(ctx) if one.topic == found.topic and one.id != found.id]
    return page(
        request, ctx, "article.html", article=found, body=body, others=others, title=f"{found.title} | Foldwell", description=shortened(data.plain(body)),
        crumbs=[("Questions", "/questions"), (found.title, f"/questions/{found.slug}")], data=[data.questions([(found, body)])],
    )  # fmt: skip


def shortened(text: str, most: int = 170) -> str:
    """Ends after a whole sentence, or after a whole word when the first sentence is too long."""
    if len(text) <= most:
        return text
    end = text.rfind(". ", 0, most)
    return text[: end + 1] if end > 0 else text[: text.rfind(" ", 0, most)] + " …"


# ---------------------------------------------------------------- contact

SAID = {
    "name": "Please tell us your name.",
    "email": "This does not look like an email address yet.",
    "phone": "Please use digits only, for example (619) 555-0123.",
    "text": "Please write one sentence at least.",
    "guests": "Please write a number.",
    "date": "Please write a day, for example 2027-06-26.",
    "zip": "A ZIP code has five digits.",
}
# The answers of the planner, and how the rest of the app calls them
ANSWERS = {"kind": "kind", "guests": "guests", "date": "event_date", "zip": "zip", "ground": "ground"}


def checked_message(given: dict[str, str]) -> tuple[InquiryIn | None, dict[str, str]]:
    """The same rules as in the API. Instead of an exception there is one sentence for each field, in the order of the form."""
    answers = {name: given[field].strip() for field, name in ANSWERS.items() if given.get(field, "").strip()}
    message = {name: value for name, value in given.items() if name not in ANSWERS}
    try:
        return InquiryIn.model_validate(message | ({"answers": answers} if answers else {})), {}
    except ValidationError as error:
        wrong = {str(part) for problem in error.errors() for part in problem["loc"]}
        return None, {field: SAID.get(field, "This does not look right.") for field in given if ANSWERS.get(field, field) in wrong}


def from_planner(given: Mapping[str, str]) -> dict[str, str]:
    """The answers in the address, as far as they make sense. Somebody may have typed them."""
    found = {field: given[field].strip() for field in ANSWERS if given.get(field, "").strip()}
    _, problems = checked_message({"name": "Any name", "email": "any@example.com", "text": "Any text"} | found)
    return {field: value for field, value in found.items() if field not in problems}


def contact_page(request: Request, ctx: Context, values: dict[str, str], problems: dict[str, str], status: int = 200) -> Response:
    guests = values.get("guests", "")
    return page(
        request, ctx, "contact.html", status=status, t=texts(request, ctx, "contact"), values=values, problems=problems, kinds=KIND_NAMES,
        is_large=request.query_params.get("large") == "1" or (guests.isdigit() and int(guests) > MOST_GUESTS),
        is_sent=request.query_params.get("sent") == "1", crumbs=[("Contact", "/contact")],
    )  # fmt: skip


@router.get("/contact")
def contact(request: Request, ctx: PublicRead) -> Response:
    return contact_page(request, ctx, from_planner(request.query_params), {})


@router.post("/contact", dependencies=[limited("message", lambda: get_settings().limit_messages)])
def write_to_us(
    request: Request, ctx: SavingForm, text: Annotated[str, Form()] = "", kind: Annotated[str, Form()] = "", guests: Annotated[str, Form()] = "",
    date: Annotated[str, Form()] = "", zip: Annotated[str, Form()] = "", ground: Annotated[str, Form()] = "", name: Annotated[str, Form()] = "",
    email: Annotated[str, Form()] = "", phone: Annotated[str, Form()] = "",
) -> Response:  # fmt: skip
    """A plain form. It works without JavaScript, and after a mistake everything that was typed is still there."""
    values = {"text": text, "kind": kind, "guests": guests, "date": date, "zip": zip, "ground": ground, "name": name, "email": email, "phone": phone}
    checked, problems = checked_message(values)
    if checked is None:
        return contact_page(request, ctx, values, problems, 422)
    said = checked.answers.model_dump(mode="json", exclude_none=True) if checked.answers else {}
    receive(ctx, "website", checked.text, checked.name, checked.email, checked.phone, answers=said)
    return RedirectResponse("/contact?sent=1", 303)


# ---------------------------------------------------------------- privacy, and what this project is


@router.get("/privacy")
def privacy(request: Request, ctx: PublicRead) -> Response:
    return page(request, ctx, "privacy.html", t=texts(request, ctx, "privacy"), hours=get_settings().demo_copy_hours, crumbs=[("Privacy", "/privacy")])


@dataclass(frozen=True, slots=True)
class Part:
    """One row of the table: real, simulated or invented, and what that means."""

    name: str
    tone: str
    word: str
    words: str


SIMULATOR = Part(
    "Payments", "wait", "Simulated",
    "A payment page inside of the project. It signs its messages in the format of Stripe, and the same code checks them. No money moves.",
)  # fmt: skip
RULES = Part(
    "The assistant", "wait", "Simple rules",
    "No language model is connected here. Rules find dates, numbers and wishes in a message, and they have to show the words that prove it.",
)  # fmt: skip
STRIPE = Part("Payments", "wait", "Test mode", "Stripe in test mode. Only test cards work, and no money moves.")
CLAUDE = Part("The assistant", "ok", "Real", "Claude reads the messages, and it has to show the words that prove every value. It decides nothing.")


def what_is_real() -> list[Part]:
    """The words follow the settings, so the page never promises too much."""
    settings = get_settings()
    return [
        Part("The company", "off", "Invented", "Name, address, people, customers and events. The phone numbers and email addresses belong to nobody."),
        Part(
            "Plan, price, stock, contract, trucks", "ok", "Real",
            "Calculated and stored by the app. The website and the office use the same code and the same rows.",
        ),
        Part(
            "The crew without a signal", "ok", "Real",
            "The phone keeps its lists and reports. The switch “No signal” in the demo blocks the requests, and everything else is the real thing.",
        ),
        Part(
            "The attacks on the proof page", "ok", "Real",
            "Eight attacks run against the real code, in a copy of the company that is deleted afterwards.",
        ),
        SIMULATOR if settings.payment_provider == "simulator" else STRIPE,
        Part("Emails", "wait", "Not sent", "Every email lands in a mailbox inside of the demo, exactly as it would arrive."),
        RULES if settings.ai_provider == "rules" else CLAUDE,
        Part(
            "The pictures", "ok", "Real",
            "Every picture is made from the same paper model that stands on the first screen. There are no stock photos.",
        ),
    ]  # fmt: skip


@router.get("/about-this-project")
def about(request: Request, ctx: PublicRead) -> Response:
    plan = look_at(ctx, draw_event(ctx, first_answers(ctx)), ways=False)
    return page(
        request, ctx, "about.html", t=texts(request, ctx, "about"), plan=plan, drawing=drawing_of(ctx, plan.document, plan.words), facts=what_is_real(),
        pieces=sum(plan.counts.values()), crumbs=[("About this project", "/about-this-project")],
    )  # fmt: skip


# ---------------------------------------------------------------- for search engines


def all_paths(ctx: Context) -> list[str]:
    """Every public page, for the sitemap and for the test that opens all of them."""
    paths = ["/", "/rentals", "/event-ideas", "/areas", "/how-it-works", "/prices-and-terms", "/questions", "/contact", "/privacy", "/about-this-project"]
    for shelf in shelves(ctx):
        paths += [shelf.path, *(card.path for card in shelf.cards)]
    paths += [f"/event-ideas/{slug}" for slug in ctx.db.scalars(select(EventIdea.slug).order_by(EventIdea.position))]
    paths += [f"/areas/{town.slug}" for town in zones(ctx)]
    return paths + [f"/questions/{article.slug}" for article in guide.articles(ctx)]


@router.get("/sitemap.xml")
def sitemap(ctx: PublicRead) -> Response:
    lines = "\n".join(f"  <url><loc>{site()}{path}</loc></url>" for path in all_paths(ctx))
    text = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{lines}\n</urlset>\n'
    return Response(text, media_type="application/xml")


PRIVATE = ("/api/", "/office", "/crew", "/portal", "/booking/", "/quote/", "/plan/", "/mailbox", "/test-payment/")


@router.get("/robots.txt")
def robots() -> Response:
    """A company that wants no listing says so on every page with "noindex". Search engines have to read the pages to find that."""
    private = "\n".join(f"Disallow: {path}" for path in PRIVATE)
    ending = f"\n\nSitemap: {site()}/sitemap.xml" if get_settings().list_in_search else ""
    return Response(f"User-agent: *\n{private}{ending}\n", media_type="text/plain")
