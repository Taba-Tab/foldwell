"""Companies and their private copies.

A visitor who only looks around reads the shared demo company. The first action that saves something creates a copy that
belongs to them. A copy keeps all ids, because every key contains the company. That is why it takes less than a second.
"""

from datetime import date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, text, update

from app.core.clock import local_day, utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError
from app.core.settings import get_settings
from app.models import Workspace, WorkspaceKind
from app.services.context import CompanyFacts

COPIES = (WorkspaceKind.VISITOR, WorkspaceKind.PROOF)
# Rows of these tables have no company wall, but belong to a company all the same.
LOOSE_TABLES = ("payment_message", "job")
LONGEST_BUILD = timedelta(hours=1)


def shared_company() -> CompanyFacts | None:
    """The company everybody can look at. With DEMO_MODE off it is the one real company."""
    with open_session(Role.APP) as db:
        row = db.scalar(select(Workspace).where(Workspace.is_current))
        return CompanyFacts.of(row) if row else None


def create_company(kind: WorkspaceKind, built_for: date, ends_at: datetime | None = None, visitor: str = "", clock_shift: int = 0) -> CompanyFacts:
    """An empty company. A demo company has one hour to become the current one. If its build fails, the cleaner removes the rest."""
    ends_at = ends_at or (utc_now() + LONGEST_BUILD if kind == WorkspaceKind.DEMO else None)
    with open_session(Role.APP) as db, db.begin():
        row = Workspace(id=uuid4(), kind=kind, built_for=built_for, created_at=utc_now(), ends_at=ends_at, visitor=visitor, clock_shift=clock_shift)
        db.add(row)
        db.flush()
        return CompanyFacts.of(row)


def make_copy(kind: WorkspaceKind = WorkspaceKind.VISITOR, visitor: str = "", hours: float | None = None) -> CompanyFacts:
    """A complete private copy of the demo company."""
    settings = get_settings()
    with open_session(Role.APP) as db, db.begin():
        source = db.scalar(select(Workspace).where(Workspace.is_current, Workspace.kind == WorkspaceKind.DEMO))
        if source is None:
            raise AppError(503, "no_demo", "The demo company is being built. Please try again in a minute.")
        now = utc_now()
        living = db.scalar(select(func.count()).select_from(Workspace).where(Workspace.kind.in_(COPIES), Workspace.ends_at > now)) or 0
        if living >= settings.demo_copies_total:
            text_for_visitor = "All private copies are in use at the moment. You can look around in the shared company, or try again in an hour."
            raise AppError(503, "no_copy_left", text_for_visitor)
        ends_at = now + timedelta(hours=settings.demo_copy_hours if hours is None else hours)
        row = Workspace(id=uuid4(), kind=kind, built_for=source.built_for, created_at=now, ends_at=ends_at, visitor=visitor, clock_shift=source.clock_shift)
        db.add(row)
        db.flush()
        db.execute(text("SELECT copy_company(:source, :goal)"), {"source": source.id, "goal": row.id})
        return CompanyFacts.of(row)


def end_copy(workspace_id: UUID) -> None:
    """The copy cannot be opened any more. The cleaner removes its rows soon."""
    with open_session(Role.APP) as db, db.begin():
        db.execute(update(Workspace).where(Workspace.id == workspace_id, Workspace.kind.in_(COPIES)).values(ends_at=utc_now()))


def move_clock(company: CompanyFacts, seconds: int) -> CompanyFacts:
    """Moves the time of one company. Only tests and proof runs do this."""
    with open_session(Role.APP) as db, db.begin():
        row = db.get_one(Workspace, company.id)
        row.clock_shift = seconds
        return CompanyFacts.of(row)


def make_current(workspace_id: UUID) -> None:
    """Switches to a new demo company in one moment. Visitors with their own copy do not notice it."""
    with open_session(Role.APP) as db, db.begin():
        # Answers that are on their way still read the old one, so it stays for a few minutes.
        db.execute(update(Workspace).where(Workspace.is_current).values(is_current=False, ends_at=utc_now() + timedelta(minutes=5)))
        db.flush()
        db.execute(update(Workspace).where(Workspace.id == workspace_id).values(is_current=True, ends_at=None))


def is_too_old(company: CompanyFacts | None) -> bool:
    with open_session(Role.APP) as db:
        row = db.get(Workspace, company.id) if company else None
        return row is None or (row.kind == WorkspaceKind.DEMO and row.built_for != local_day(utc_now()))


def company_tables() -> list[str]:
    """All tables of a company, ordered so that rows are deleted before the rows they link to."""
    from app.models import Base

    return [table.name for table in reversed(Base.metadata.sorted_tables) if table.name != "workspace" and "workspace_id" in table.primary_key.columns]


def delete_ended() -> int:
    """Deletes copies whose time is over, with the one database role that may do this. Table by table, so no lock lasts long."""
    deleted = 0
    with open_session(Role.CLEANER) as db:
        with db.begin():
            ended = [row.id for row in db.execute(select(Workspace.id))]
        for workspace_id in ended:
            with db.begin():
                for name in (*company_tables(), *LOOSE_TABLES):
                    db.execute(text(f"DELETE FROM {name} WHERE workspace_id = :id"), {"id": workspace_id})  # noqa: S608
                db.execute(text("DELETE FROM workspace WHERE id = :id"), {"id": workspace_id})
            deleted += 1
    return deleted
