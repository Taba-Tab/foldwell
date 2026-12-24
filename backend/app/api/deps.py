"""Who may use a route, for which company it works, and the one transaction around it.

Every route names its access with one of the types at the end of this file. tests/test_permissions.py reads them from the
running app and compares them with a table that a person has written.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from enum import StrEnum
from typing import Annotated, Any

from fastapi import Depends, Request

from app.core.database import Role
from app.core.errors import AppError
from app.core.limits import limit, visitor_of
from app.core.security import same
from app.core.settings import get_settings
from app.models import MemberRole
from app.services.context import Context, work_in
from app.services.sessions import Browser, find_browser, move_session, start_session
from app.services.workspaces import make_copy, shared_company


class Access(StrEnum):
    PUBLIC = "public"
    CUSTOMER = "customer"
    CREW = "crew"
    OFFICE = "office"  # the owner may do everything that the office may do
    OWNER = "owner"


ALLOWED = {Access.CREW: {MemberRole.CREW}, Access.OFFICE: {MemberRole.OFFICE, MemberRole.OWNER}, Access.OWNER: {MemberRole.OWNER}}
SAFE = ("GET", "HEAD", "OPTIONS")


def cookie_name() -> str:
    """With the prefix __Host- a browser only accepts the cookie over HTTPS and from exactly this address."""
    return "__Host-foldwell" if get_settings().cookie_secure else "foldwell_session"


def browser_of(request: Request) -> Browser:
    """Reads the cookie once per request. Without a valid session, the visitor sees the shared company."""
    known: Browser | None = getattr(request.state, "browser", None)
    if known is None:
        known = find_browser(request.cookies.get(cookie_name()))
        if known is None:
            company = shared_company()
            if company is None:
                raise AppError(503, "no_company", "The company is being set up. Please try again in a minute.")
            known = Browser(company)
        request.state.browser = known
    return known


def check_csrf(request: Request, browser: Browser) -> None:
    """The browser sends a second secret with every change. Another website cannot read it, even when it could send our cookie."""
    if browser.session and not same(request.headers.get("x-csrf-token", ""), browser.session.csrf_token):
        raise AppError(403, "csrf", "This page is out of date. Please reload it and try again.")


def own_company(request: Request, browser: Browser) -> Browser:
    """Before something is saved: in the demo every visitor works in a private copy, and the first change creates it."""
    if get_settings().demo_mode and not browser.company.is_copy:
        visitor = visitor_of(request)
        limit(visitor, "copy", get_settings().demo_copies_per_visitor, "You have started several private copies already. Please try again in an hour.")
        company = make_copy(visitor=visitor)
        if browser.session is None:
            browser = start_session(company)
        else:
            move_session(browser.session, company)
            browser.company = company
    elif browser.session is None:
        browser = start_session(browser.company)
    request.state.browser = browser
    return browser


class Needs:
    """The check in front of a route.

    A form that works without a script cannot send our second secret. In front of it stand the origin check of the gate and
    the cookie that browsers do not send along with changes from other websites.
    """

    def __init__(self, access: Access, saves: bool = False, by_form: bool = False) -> None:
        self.access = access
        self.saves = saves
        self.by_form = by_form

    def __call__(self, request: Request) -> Browser:
        browser = browser_of(request)
        if request.method not in SAFE and not self.by_form:
            check_csrf(request, browser)
        if self.access == Access.CUSTOMER and browser.customer_id is None:
            raise AppError(401, "sign_in", "Please sign in with the link that we send you by email.")
        if self.access in ALLOWED:
            if browser.role is None:
                raise AppError(401, "sign_in", "Please sign in first.")
            if browser.role not in ALLOWED[self.access]:
                raise AppError(403, "not_allowed", "Your role does not include this page.")
        return own_company(request, browser) if self.saves else browser


@contextmanager
def portal_work(browser: Browser) -> Iterator[Context]:
    """Reads with the database role of the portal, which sees the rows of one customer.

    This role cannot read the settings of the company, so they are read before, with the role of the app.
    """
    with work_in(browser.company) as ctx:
        terms = ctx.terms
    with work_in(browser.company, browser.actor, Role.PORTAL) as ctx:
        ctx.terms = terms
        yield ctx


def _context(needs: Needs, role: Role = Role.APP) -> Any:
    def open_context(browser: Annotated[Browser, Depends(needs)]) -> Iterator[Context]:
        with portal_work(browser) if role == Role.PORTAL else work_in(browser.company, browser.actor, role) as ctx:
            yield ctx

    # "function": the transaction is saved before the answer is sent. So nobody ever sees "saved" for something that is not.
    return Depends(open_context, scope="function")


Visitor = Annotated[Browser, Depends(Needs(Access.PUBLIC))]
Customer = Annotated[Browser, Depends(Needs(Access.CUSTOMER))]
SavingVisitor = Annotated[Browser, Depends(Needs(Access.PUBLIC, saves=True))]
SavingCustomer = Annotated[Browser, Depends(Needs(Access.CUSTOMER, saves=True))]
SavingOffice = Annotated[Browser, Depends(Needs(Access.OFFICE, saves=True))]
SavingCrew = Annotated[Browser, Depends(Needs(Access.CREW, saves=True))]

PublicRead = Annotated[Context, _context(Needs(Access.PUBLIC))]
PublicWrite = Annotated[Context, _context(Needs(Access.PUBLIC, saves=True))]
PlainForm = Annotated[Context, _context(Needs(Access.PUBLIC, by_form=True))]
SavingForm = Annotated[Context, _context(Needs(Access.PUBLIC, saves=True, by_form=True))]
# The portal reads with its own database role, which sees one customer only.
PortalRead = Annotated[Context, _context(Needs(Access.CUSTOMER), Role.PORTAL)]
CrewRead = Annotated[Context, _context(Needs(Access.CREW))]
CrewWrite = Annotated[Context, _context(Needs(Access.CREW, saves=True))]
OfficeRead = Annotated[Context, _context(Needs(Access.OFFICE))]
OfficeWrite = Annotated[Context, _context(Needs(Access.OFFICE, saves=True))]
OwnerRead = Annotated[Context, _context(Needs(Access.OWNER))]
OwnerWrite = Annotated[Context, _context(Needs(Access.OWNER, saves=True))]


def limited(action: str, most: Callable[[], int]) -> Any:
    """Counts the use of a route per visitor and hour."""

    def count(request: Request) -> None:
        limit(visitor_of(request), action, most())

    return Depends(count)
