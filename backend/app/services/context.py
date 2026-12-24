"""Everything a service needs to know: the database, the company, the time and the person who acts."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import cached_property
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.clock import local_day, utc_now
from app.core.database import Role, company_session, open_session
from app.core.errors import CompanyGone
from app.models import Activity, MemberRole, Workspace, WorkspaceKind
from app.services.company_settings import Terms, load_terms


@dataclass(frozen=True, slots=True)
class Actor:
    """Who does something. Its name appears in the history of an order."""

    name: str = "The app"
    member_id: int | None = None
    role: MemberRole | None = None
    customer_id: int | None = None


SYSTEM = Actor()


@dataclass(frozen=True, slots=True)
class CompanyFacts:
    id: UUID
    kind: WorkspaceKind
    clock_shift: int = 0
    ends_at: datetime | None = None

    @classmethod
    def of(cls, row: Workspace) -> CompanyFacts:
        return cls(row.id, row.kind, row.clock_shift, row.ends_at)

    @property
    def is_copy(self) -> bool:
        return self.kind in (WorkspaceKind.VISITOR, WorkspaceKind.PROOF)


@dataclass
class Context:
    db: Session
    company: CompanyFacts
    actor: Actor = SYSTEM
    # Set once, so that everything in one request happens at the same moment
    now: datetime = field(default_factory=utc_now)

    @property
    def workspace_id(self) -> UUID:
        return self.company.id

    @cached_property
    def today(self) -> date:
        return local_day(self.now)

    @cached_property
    def terms(self) -> Terms:
        """All settings of this company, read once per request."""
        return load_terms(self.db)

    def forget_terms(self) -> None:
        self.__dict__.pop("terms", None)

    def as_actor(self, actor: Actor) -> Context:
        return Context(self.db, self.company, actor, self.now)

    def record(self, subject: str, subject_id: int | None, action: str, old: object = "", new: object = "") -> None:
        """Writes the history: who changed what, when, from which value to which."""
        self.db.add(
            Activity(
                workspace_id=self.workspace_id,
                at=self.now,
                member_id=self.actor.member_id,
                actor=self.actor.name,
                subject=subject,
                subject_id=subject_id,
                action=action,
                old=str(old),
                new=str(new),
            )
        )


def moment_of(company: CompanyFacts) -> datetime:
    """The time in this company. Tests and proof runs move it to jump over a deadline."""
    return utc_now() + timedelta(seconds=company.clock_shift)


@contextmanager
def work_in(company: CompanyFacts, actor: Actor = SYSTEM, role: Role = Role.APP) -> Iterator[Context]:
    """One transaction for one company, saved at the end."""
    with company_session(company.id, role, actor.customer_id if role == Role.PORTAL else None) as db:
        yield Context(db, company, actor, moment_of(company))


def find_company(workspace_id: UUID | None) -> CompanyFacts | None:
    if workspace_id is None:
        return None
    with open_session(Role.APP) as db:
        row = db.get(Workspace, workspace_id)
        return CompanyFacts.of(row) if row else None


@contextmanager
def work_for(workspace_id: UUID | None, actor: Actor = SYSTEM) -> Iterator[Context]:
    """The same for a job, which only knows the id of its company."""
    company = find_company(workspace_id)
    if company is None:
        raise CompanyGone
    with work_in(company, actor) as ctx:
        yield ctx
