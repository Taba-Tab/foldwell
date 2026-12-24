"""Who sits in front of the browser: signing in and out, invitations, and the role buttons of the demo."""

from typing import Annotated, Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.api.deps import SavingVisitor, Visitor, limited, portal_work
from app.core.settings import get_settings
from app.models import Customer, LinkPurpose
from app.services.sessions import Browser, end_session
from app.services.sign_in import accept_invitation, link_works, send_portal_link, sign_in_with_link, sign_in_with_password

router = APIRouter(tags=["Session"])
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Token = Annotated[str, StringConstraints(min_length=20, max_length=100)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(Strict):
    email: Email
    password: Annotated[str, StringConstraints(max_length=200)]


class LinkIn(Strict):
    email: Email


class TokenIn(Strict):
    token: Token


class InvitationIn(TokenIn):
    password: Annotated[str, StringConstraints(max_length=200)]


def name_of(browser: Browser) -> str:
    if browser.customer_id is None:
        return browser.actor.name if browser.role else ""
    with portal_work(browser) as ctx:
        customer = ctx.db.get(Customer, (ctx.workspace_id, browser.customer_id))
        return customer.name if customer else ""


def session_out(browser: Browser) -> dict[str, Any]:
    ends = browser.company.ends_at
    return {
        "role": browser.role or ("customer" if browser.customer_id else "visitor"),
        "name": name_of(browser),
        "customer_id": browser.customer_id,
        "csrf": browser.csrf_token,
        "is_copy": browser.company.is_copy,
        "copy_ends_at": ends.isoformat() if ends else None,
        "demo": get_settings().demo_mode,
        "bookings": browser.bookings,
    }


@router.get("/session")
def read_session(browser: Visitor) -> dict[str, Any]:
    return session_out(browser)


@router.post("/session/login", dependencies=[limited("sign_in", lambda: get_settings().limit_sign_ins)])
def login(wish: LoginIn, browser: Visitor, request: Request) -> dict[str, Any]:
    request.state.browser = sign_in_with_password(browser, wish.email, wish.password)
    return session_out(request.state.browser)


@router.post("/session/logout")
def logout(browser: Visitor, request: Request) -> dict[str, bool]:
    if browser.session:
        end_session(browser.session)
    request.state.browser, request.state.signed_out = None, True
    return {"ok": True}


@router.post("/session/invitation", dependencies=[limited("sign_in", lambda: get_settings().limit_sign_ins)])
def invitation(wish: InvitationIn, browser: Visitor, request: Request) -> dict[str, Any]:
    """A new team member chooses a password and is signed in."""
    request.state.browser = accept_invitation(wish.token, wish.password, browser)
    return session_out(request.state.browser)


@router.post("/portal/link", status_code=202, dependencies=[limited("link", lambda: get_settings().limit_links)])
def ask_for_link(wish: LinkIn, browser: SavingVisitor) -> dict[str, str]:
    """The answer is always the same, whether the address is known or not. In the demo, the email lands in the visitor's own copy."""
    send_portal_link(browser.company, wish.email)
    return {"message": "If this address belongs to an event, the link is on its way. It works for 15 minutes."}


@router.post("/portal/link/check")
def check_link(wish: TokenIn, _: Visitor) -> dict[str, bool]:
    """For the page behind the link. It does not use the link up."""
    return {"works": link_works(wish.token, LinkPurpose.PORTAL) or link_works(wish.token, LinkPurpose.INVITE)}


@router.post("/portal/session", dependencies=[limited("sign_in", lambda: get_settings().limit_sign_ins)])
def open_portal(wish: TokenIn, browser: Visitor, request: Request) -> dict[str, Any]:
    request.state.browser = sign_in_with_link(wish.token, browser)
    return session_out(request.state.browser)
