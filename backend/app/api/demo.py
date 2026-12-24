"""The demo: private copies and the buttons that change the role."""

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.api.deps import PublicRead, SavingVisitor, Visitor, limited
from app.api.files import show_letter
from app.api.session import Strict, session_out
from app.core.errors import AppError, not_found
from app.core.settings import get_settings
from app.models import Customer, Member, MemberRole, Order, OrderState, Workspace
from app.services.context import Context, work_in
from app.services.outbox import letter_html, letters
from app.services.sessions import Browser, move_session, start_session
from app.services.workspaces import end_copy, shared_company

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
            # The customer of the order that was booked in this browser, otherwise somebody with a booked event soon
            wanted = select(Order.customer_id).where(Order.customer_id.is_not(None))
            own = ctx.db.scalar(wanted.where(Order.code.in_(browser.bookings)).order_by(Order.id.desc()).limit(1)) if browser.bookings else None
            soon = wanted.where(Order.state == OrderState.BOOKED, Order.event_date > ctx.today).order_by(Order.event_date, Order.id).limit(1)
            customer = own or ctx.db.scalar(soon) or ctx.db.scalar(select(Customer.id).order_by(Customer.id).limit(1))
            if customer is None:
                raise not_found("customer")
            return None, customer
        member = ctx.db.scalar(select(Member.id).where(Member.role == MemberRole(role), Member.is_active).order_by(Member.id).limit(1))
        if member is None:
            raise not_found("person")
        return member, None


@router.get("/letters")
def mailbox(ctx: PublicRead) -> list[dict[str, Any]]:
    """What the app has written since this visitor works in an own copy. A real company shows its outbox to the office only."""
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
        move_session(browser.session, company)
        browser.company = company
    return session_out(browser)
