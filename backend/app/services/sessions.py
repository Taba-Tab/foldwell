"""Browsers and who is signed in there. The browser keeps a random token, the database only its digest."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.security import digest, new_token
from app.models import LoginSession, Member, MemberRole, Workspace, WorkspaceKind
from app.services.context import SYSTEM, Actor, CompanyFacts, work_in

LASTS = timedelta(days=14)


@dataclass(slots=True)
class Browser:
    """The browser behind a request: which company it looks at, and who sits in front of it."""

    company: CompanyFacts
    session: LoginSession | None = None
    actor: Actor = SYSTEM
    # Set when this request has created or renewed the session. The cookie is sent with the answer.
    new_token: str = ""

    @property
    def role(self) -> MemberRole | None:
        return self.actor.role

    @property
    def customer_id(self) -> int | None:
        return self.session.customer_id if self.session else None

    @property
    def csrf_token(self) -> str:
        return self.session.csrf_token if self.session else ""

    @property
    def bookings(self) -> list[str]:
        """Codes of orders that were started in this browser."""
        return list(self.session.bookings) if self.session else []

    @property
    def tour(self) -> int | None:
        return self.session.tour if self.session else None


def find_browser(token: str | None) -> Browser | None:
    """The session of a cookie, or None if it does not exist, is too old, or its demo copy has ended."""
    if not token:
        return None
    now = utc_now()
    with open_session(Role.APP) as db:
        row = db.execute(
            select(LoginSession, Workspace)
            .join(Workspace, Workspace.id == LoginSession.workspace_id)
            .where(LoginSession.token_hash == digest(token), LoginSession.expires_at > now)
        ).first()
    if row is None or (row.Workspace.ends_at and row.Workspace.ends_at <= now) or (row.Workspace.kind == WorkspaceKind.DEMO and not row.Workspace.is_current):
        return None
    company = CompanyFacts.of(row.Workspace)
    return Browser(company, row.LoginSession, _actor(company, row.LoginSession))


def _actor(company: CompanyFacts, session: LoginSession) -> Actor:
    if session.member_id is None:
        return Actor("Customer" if session.customer_id else "Visitor", customer_id=session.customer_id)
    with work_in(company) as ctx:
        member = ctx.db.get(Member, (company.id, session.member_id))
    if member is None or not member.is_active:
        return Actor("Visitor", customer_id=session.customer_id)
    return Actor(member.name, member.id, member.role, session.customer_id)


def start_session(
    company: CompanyFacts, member_id: int | None = None, customer_id: int | None = None, old: LoginSession | None = None, tour: int | None = None
) -> Browser:
    """Always a new token. The old one ends, so nobody can prepare a session and wait for somebody to sign in with it."""
    token, now = new_token(), utc_now()
    ends = min(now + LASTS, company.ends_at) if company.ends_at else now + LASTS
    bookings = list(old.bookings) if old and old.workspace_id == company.id else []
    tour = tour or (old.tour if old else None)
    session = LoginSession(
        token_hash=digest(token), workspace_id=company.id, member_id=member_id, customer_id=customer_id, bookings=bookings, tour=tour,
        csrf_token=new_token(), created_at=now, expires_at=ends,
    )  # fmt: skip
    with open_session(Role.APP) as db, db.begin():
        if old:
            db.execute(delete(LoginSession).where(LoginSession.token_hash == old.token_hash))
        db.add(session)
    return Browser(company, session, _actor(company, session), token)


def move_session(session: LoginSession, company: CompanyFacts) -> None:
    """The visitor has got a private copy. All ids are the same there, so they stay who they were."""
    session.workspace_id, session.expires_at = company.id, company.ends_at or session.expires_at
    values = {"workspace_id": company.id, "expires_at": session.expires_at}
    with open_session(Role.APP) as db, db.begin():
        db.execute(update(LoginSession).where(LoginSession.token_hash == session.token_hash).values(**values))


def start_over(session: LoginSession, company: CompanyFacts) -> None:
    """The own copy is gone, and so are the bookings in it. The tour begins again."""
    session.bookings, session.tour = [], 1 if session.tour else None
    with open_session(Role.APP) as db, db.begin():
        db.execute(update(LoginSession).where(LoginSession.token_hash == session.token_hash).values(bookings=[], tour=session.tour))
    move_session(session, company)


def remember_booking(session: LoginSession, code: str) -> None:
    if code not in session.bookings:
        session.bookings = [*session.bookings[-9:], code]
        with open_session(Role.APP) as db, db.begin():
            db.execute(update(LoginSession).where(LoginSession.token_hash == session.token_hash).values(bookings=session.bookings))


def set_tour(db: Session, session: LoginSession, step: int | None) -> None:
    session.tour = step
    db.execute(update(LoginSession).where(LoginSession.token_hash == session.token_hash).values(tour=step))


def let_in(session: LoginSession, customer_id: int) -> None:
    """Somebody has booked with an address that is new to us. They may see this booking at once, but the address is not proven."""
    session.customer_id, session.is_proven = customer_id, False
    with open_session(Role.APP) as db, db.begin():
        db.execute(update(LoginSession).where(LoginSession.token_hash == session.token_hash).values(customer_id=customer_id, is_proven=False))


def close_unproven(company_id: UUID, customer_id: int, but: LoginSession | None = None) -> None:
    """The address of this customer is used somewhere else. Browsers that never proved it lose their access to the portal."""
    others = update(LoginSession).where(LoginSession.workspace_id == company_id, LoginSession.customer_id == customer_id, LoginSession.is_proven.is_(False))
    if but:
        others = others.where(LoginSession.token_hash != but.token_hash)
    with open_session(Role.APP) as db, db.begin():
        db.execute(others.values(customer_id=None, is_proven=True))


def end_session(session: LoginSession) -> None:
    with open_session(Role.APP) as db, db.begin():
        db.execute(delete(LoginSession).where(LoginSession.token_hash == session.token_hash))


def forget_old_sessions(now: datetime) -> None:
    with open_session(Role.APP) as db, db.begin():
        db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
