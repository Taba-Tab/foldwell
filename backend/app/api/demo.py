"""The demo: private copies and the buttons that change the role."""

from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import Field
from sqlalchemy import and_, select

from app.api.deps import PublicRead, SavingVisitor, Visitor, limited, own_company
from app.api.files import show_letter
from app.api.session import Strict, session_out
from app.core.clock import at_local, utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError, not_found
from app.core.settings import get_settings
from app.data.people import ANA
from app.models import Customer, Member, MemberRole, Order, Stop, StopState, Trip, TripCrew, Workspace
from app.services.context import Context, moment_of, work_in
from app.services.outbox import letter_html, letters
from app.services.sessions import Browser, set_tour, start_over, start_session
from app.services.tour import STEPS, open_step, strip
from app.services.workspaces import end_copy, move_clock, shared_company

router = APIRouter(prefix="/demo", tags=["Demo"])


class RoleIn(Strict):
    role: Literal["owner", "office", "crew", "customer", "visitor"]


def demo_only() -> None:
    if not get_settings().demo_mode:
        raise not_found("page")


@router.post("/start")
def start(browser: SavingVisitor) -> dict[str, Any]:
    """Creates the private copy now instead of at the first change."""
    demo_only()
    return session_out(browser)


@router.post("/role", dependencies=[limited("role", lambda: get_settings().limit_sign_ins * 10)])
def change_role(wish: RoleIn, browser: Visitor, request: Request) -> dict[str, Any]:
    """Signs in as a person of the demo company without a password. Looking around does not need a private copy."""
    demo_only()
    member_id, customer_id = find_person(browser, wish.role)
    request.state.browser = start_session(browser.company, member_id=member_id, customer_id=customer_id, old=browser.session)
    return session_out(request.state.browser)


def find_person(browser: Browser, role: str) -> tuple[int | None, int | None]:
    if role == "visitor":
        return None, None
    with work_in(browser.company) as ctx:
        if role == "customer":
            # The customer of the order that was booked in this browser, otherwise Ana, whose wedding has a story
            wanted = select(Order.customer_id).where(Order.customer_id.is_not(None))
            own = ctx.db.scalar(wanted.where(Order.code.in_(browser.bookings)).order_by(Order.id.desc()).limit(1)) if browser.bookings else None
            customer = own or ctx.db.scalar(select(Customer.id).order_by(Customer.email != ANA.email, Customer.id).limit(1))
            if customer is None:
                raise not_found("customer")
            return None, customer
        member = crew_member(ctx, browser.bookings) if role == "crew" else None
        member = member or ctx.db.scalar(select(Member.id).where(Member.role == MemberRole(role), Member.is_active).order_by(Member.id).limit(1))
        if member is None:
            raise not_found("person")
        return member, None


def crew_member(ctx: Context, bookings: list[str]) -> int | None:
    """Somebody on the truck with the event that was booked in this browser, otherwise somebody with a stop today."""
    near = [ctx.today - timedelta(1), ctx.today, ctx.today + timedelta(1)]
    on_road = (
        select(TripCrew.member_id)
        .join(Trip, and_(Trip.workspace_id == TripCrew.workspace_id, Trip.id == TripCrew.trip_id))
        .join(Stop, and_(Stop.workspace_id == Trip.workspace_id, Stop.trip_id == Trip.id))
        .where(Trip.day.in_(near), Stop.state != StopState.CANCELLED)
        .order_by(Trip.day != ctx.today, Trip.day, Trip.id, TripCrew.member_id)
        .limit(1)
    )
    own = on_road.join(Order, and_(Order.workspace_id == Stop.workspace_id, Order.id == Stop.order_id)).where(Order.code.in_(bookings))
    return (ctx.db.scalar(own) if bookings else None) or ctx.db.scalar(on_road)


class TourIn(Strict):
    step: int = Field(ge=0, le=len(STEPS))


@router.get("/tour")
def read_tour(browser: Visitor, ctx: PublicRead) -> dict[str, Any]:
    """Which step is open, and what is done. The pages ask again after every change."""
    demo_only()
    return {"tour": strip(ctx, browser)}


@router.post("/tour", dependencies=[limited("tour", lambda: get_settings().limit_sign_ins * 10)])
def go_to_step(wish: TourIn, browser: Visitor, request: Request) -> dict[str, str | None]:
    """Opens a step of the tour as the right person, and finishes what comes before it. Step 0 leaves the tour."""
    demo_only()
    if wish.step == 0:
        with open_session(Role.APP) as db, db.begin():
            if browser.session:
                set_tour(db, browser.session, None)
        return {"goal": None}
    if wish.step > 1:
        browser = own_company(request, browser)
    goal = open_step(browser, wish.step)
    browser = start_session(browser.company, member_id=goal.member_id, customer_id=goal.customer_id, old=browser.session, tour=wish.step)
    request.state.browser = browser
    return {"goal": goal.path}


class ClockIn(Strict):
    day: date
    minute: int = Field(default=420, ge=0, lt=1440)


@router.post("/clock")
def move(wish: ClockIn, browser: SavingVisitor) -> dict[str, str]:
    """Moves the clock of the own copy, so that tests can jump over deadlines. It exists only when ALLOW_TEST_CLOCK is on."""
    if not get_settings().allow_test_clock:
        raise not_found("page")
    seconds = int((at_local(wish.day, wish.minute) - utc_now()).total_seconds())
    browser.company = move_clock(browser.company, seconds)
    return {"now": moment_of(browser.company).isoformat()}


@router.get("/letters")
def mailbox(ctx: PublicRead) -> list[dict[str, Any]]:
    """What the app has written since this visitor works in their own copy. A real company shows its outbox to the office only."""
    demo_only()
    since = copied_at(ctx)
    return letters(ctx, since=since) if since else []


@router.get("/letters/{letter_id}")
def mailbox_letter(letter_id: int, ctx: PublicRead) -> Response:
    demo_only()
    since = copied_at(ctx)
    if since is None:
        raise not_found("email")
    return show_letter(letter_html(ctx, letter_id, since=since))


def copied_at(ctx: Context) -> datetime | None:
    copy = ctx.db.get(Workspace, ctx.workspace_id)
    return copy.created_at if copy and ctx.company.is_copy else None


@router.post("/reset")
def reset(browser: Visitor) -> dict[str, Any]:
    """Throws the private copy away. The next change starts a fresh one."""
    demo_only()
    company = shared_company()
    if company is None:
        raise AppError(503, "no_company", "The company is being set up. Please try again in a minute.")
    if browser.session and browser.company.is_copy:
        end_copy(browser.company.id)
        start_over(browser.session, company)
        browser.company = company
    return session_out(browser)
