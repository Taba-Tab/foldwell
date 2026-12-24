"""Pages whose content is built in the browser: planner, booking, portal, office and crew. And the page of the test payment."""

from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import RedirectResponse
from markupsafe import Markup
from pydantic import ValidationError
from sqlalchemy import select

from app.adapters.payments.simulator import Button, press
from app.api.deps import PlainForm, PublicRead
from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.errors import not_found
from app.core.settings import get_settings
from app.domain.planning.rules import KIND_NAMES, MOST_GUESTS
from app.domain.planning.sheet import svg
from app.models import Order, SimulatorPage
from app.schemas.plans import Answers, PlanDocument, PlanOut
from app.services.catalog import load_catalog
from app.services.context import Context, find_company, work_in
from app.services.plans import company_of_plan, draw_event, look_at, plan_by_code
from app.website.pages import first_plan
from app.website.view import TEMPLATES, built_files, on_this_site, page

router = APIRouter(include_in_schema=False)
PLANNER, PORTAL, OFFICE, CREW = (f"src/{part}/main.tsx" for part in ("planner", "portal", "office", "crew"))


# ---------------------------------------------------------------- the planner

# The names in the address, and the answers they stand for
ASKED = {name: name for name in ("kind", "guests", "zip", "style", "cover", "seating", "ground")} | {"date": "event_date"}


def asked(ctx: Context, request: Request) -> Answers:
    """The answers in the address. Anything that makes no sense is replaced by the normal answer, so a link never breaks."""
    given = {ASKED[key]: value for key, value in request.query_params.items() if key in ASKED and value}
    while True:
        try:
            answers = first_plan(ctx, **given)
        except ValidationError as error:
            wrong = {str(problem["loc"][0]) for problem in error.errors() if problem["loc"]}
            if not wrong & given.keys():
                return first_plan(ctx)
            given = {name: value for name, value in given.items() if name not in wrong}
            continue
        return answers if answers.event_date > ctx.today else answers.model_copy(update={"event_date": first_plan(ctx).event_date})


def planner_page(request: Request, ctx: Context, plan: PlanOut) -> Response:
    document = PlanDocument.model_validate(plan.document)
    # The drawing contains numbers and one text, and svg() has made this text harmless.
    drawing = Markup(svg(document.drawing(), document.yard(), plan.words, load_catalog(ctx).models))  # noqa: S704
    title = f"{plan.name or plan.title} for {document.answers.guests}, drawn to scale"
    return page(
        request, ctx, "plan.html", entry=PLANNER, title=f"{title} | Foldwell", plan=plan, answers=document.answers, kinds=KIND_NAMES, drawing=drawing,
        view=plan.model_dump(mode="json"), description=f"{plan.words} The price follows every change.",
    )  # fmt: skip


@router.get("/plan")
def planner(request: Request, ctx: PublicRead) -> Response:
    """Four answers in the address are enough for a finished plan, also without JavaScript."""
    guests = request.query_params.get("guests", "")
    if guests.isdigit() and int(guests) > MOST_GUESTS:
        known = {name: request.query_params.get(name, "") for name in ("kind", "guests", "date", "zip")}
        return RedirectResponse(f"/contact?{urlencode(known | {'large': '1'})}", 303)
    return planner_page(request, ctx, look_at(ctx, draw_event(ctx, asked(ctx, request)), versions=True))


@router.get("/plan/{code}")
def saved_plan(code: str, request: Request, ctx: PublicRead) -> Response:
    """A shared plan. It may live in the private copy of somebody else, then it opens as a starting point for an own one."""
    own = plan_by_code(ctx, code)
    if own:
        return planner_page(request, ctx, seen(ctx, own, True))
    company = find_company(company_of_plan(ctx, code))
    if company:
        with work_in(company) as other:
            plan = plan_by_code(other, code)
            if plan:
                return planner_page(request, other, seen(other, plan, False))
    return page(request, ctx, "error.html", status=404, title="This plan does not exist any more.", number="",
                message="Plans of the demo live for one day. Four answers draw a new one.")  # fmt: skip


def seen(ctx: Context, plan: Any, is_own: bool) -> PlanOut:
    out = look_at(ctx, PlanDocument.model_validate(plan.document), versions=True)
    return out.model_copy(update={"code": plan.code, "name": plan.name, "version": plan.version, "is_own": is_own})


# ---------------------------------------------------------------- booking, portal, office, crew


def shell(request: Request, ctx: Context, part: str, entry: str, title: str, with_header: bool = False, **values: Any) -> Response:
    name = f"{title} | {ctx.terms.business.name}"
    return page(request, ctx, "app.html", entry=entry, title=name, part=part, with_header=with_header, **values)


@router.get("/booking/{code}")
@router.get("/booking/{code}/thank-you")
@router.get("/quote/{code}")
def booking(code: str, request: Request, ctx: PublicRead) -> Response:
    known = ctx.db.scalar(select(Order.id).where(Order.code == code))
    if known is None:
        return page(request, ctx, "error.html", status=404, title="We cannot find this booking.", number="",
                    message="Bookings of the demo live for one day in the private copy of a visitor. Draw a plan, and book it again.")  # fmt: skip
    return shell(request, ctx, "portal", PORTAL, "Your booking", True)


@router.get("/mailbox")
def mailbox(request: Request, ctx: PublicRead) -> Response:
    """Only the demo has a mailbox. A real customer reads the emails in the own one."""
    if not get_settings().demo_mode:
        raise not_found("page")
    return shell(request, ctx, "portal", PORTAL, "Your demo mailbox", True)


@router.get("/portal")
@router.get("/portal/{path:path}")
def portal(request: Request, ctx: PublicRead, path: str = "") -> Response:
    return shell(request, ctx, "portal", PORTAL, "My events", True)


@router.get("/office")
@router.get("/office/{path:path}")
def office(request: Request, ctx: PublicRead, path: str = "") -> Response:
    return shell(request, ctx, "office", OFFICE, "Office")


@router.get("/crew-worker.js")
def crew_worker(ctx: PublicRead) -> Response:
    """The small program that lets the crew view open without a signal. A new build changes its text, so phones notice it."""
    files = [*built_files(CREW), "/crew.webmanifest", "/icons/icon.svg"]
    version = sha256("".join((*files, ctx.terms.business.name)).encode()).hexdigest()[:12]
    text = TEMPLATES.get_template("crew-worker.js").render(version=version, files=files)
    return Response(text, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@router.get("/crew/kept-page")
def kept_page(request: Request, ctx: PublicRead) -> Response:
    """The page that stays on the phone. It belongs to nobody: no name, and no secret of a session."""
    return crew_page(request, ctx, csrf="", is_copy=False, role="crew")


@router.get("/crew")
@router.get("/crew/{path:path}")
def crew(request: Request, ctx: PublicRead, path: str = "") -> Response:
    return crew_page(request, ctx)


def crew_page(request: Request, ctx: Context, **values: Any) -> Response:
    return shell(request, ctx, "crew", CREW, "Crew", manifest="/crew.webmanifest", **values)


# ---------------------------------------------------------------- the test payment

TRICKS = [
    (Button.DECLINE, "The card is declined", "Nothing is booked, and you can try again."),
    (Button.PAY_AND_CLOSE, "Pay and close the window", "You never return to our page. The booking still arrives."),
    (Button.SEND_TWICE, "Pay, the message arrives twice", "It counts once."),
    (Button.SEND_LATE, "Pay, the message is 20 seconds late", "The page says that it is checking, and nothing else."),
    (Button.WRONG_ORDER, "Pay, messages in the wrong order", "“Expired” arrives before “paid”. The result is the same."),
]


def payment_page(request: Request, ctx: Context, found: SimulatorPage | None, state: str, declined: bool = False) -> Response:
    values: dict[str, Any] = {
        "state": state, "declined": declined, "tricks": TRICKS, "amount": Decimal(found.amount_cents) / 100 if found else 0,
        "title_of_page": found.title if found else "", "cancel_url": on_this_site(found.cancel_url) if found else "/",
    }  # fmt: skip
    return page(request, ctx, "test_payment.html", title="Test payment. No money moves.", **values)


@router.get("/test-payment/{reference}")
def test_payment(reference: str, request: Request, ctx: PublicRead) -> Response:
    with open_session(Role.APP) as db:
        found = db.get(SimulatorPage, reference)
    is_open = found is not None and found.status == "open" and found.expires_at > utc_now()
    return payment_page(request, ctx, found, "open" if is_open else "over")


@router.post("/test-payment/{reference}")
def press_button(reference: str, button: Annotated[Button, Form()], request: Request, ctx: PlainForm) -> Response:
    """Works without a script, like a real payment page of another company."""
    found = press(reference, button)
    if found is None:
        return test_payment(reference, request, ctx)
    if button == Button.DECLINE:
        return payment_page(request, ctx, found, "open", declined=True)
    if button == Button.PAY_AND_CLOSE:
        return payment_page(request, ctx, found, "closed")
    return RedirectResponse(on_this_site(found.success_url), 303)
