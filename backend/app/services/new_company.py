"""The first start for a real company, without the demo: the start values of the catalog and one owner with an invitation."""

from sqlalchemy import select

from app.core.clock import local_day, utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError
from app.core.settings import get_settings
from app.data.company import write_basics
from app.models import Email, MemberRole, Workspace, WorkspaceKind
from app.services.context import Actor, CompanyFacts, work_in
from app.services.sign_in import invite
from app.services.workspaces import create_company, make_current


def open_company(owner: str, email: str) -> tuple[CompanyFacts, str]:
    """Answers the text of the invitation too. While no mail server is connected, this is the only way to read the link."""
    if get_settings().demo_mode:
        raise AppError(409, "demo", "DEMO_MODE is on. Set it to false in .env first, or the demo would replace the company every night.")
    with open_session(Role.APP) as db:
        if db.scalar(select(Workspace.id).where(Workspace.kind == WorkspaceKind.COMPANY)):
            raise AppError(409, "company_exists", "This database has a company already. New people are invited on the page Team.")
    company = create_company(WorkspaceKind.COMPANY, local_day(utc_now()))
    with work_in(company, Actor("Foldwell")) as ctx:
        write_basics(ctx)
        invite(ctx, owner, email, MemberRole.OWNER)
        letter = ctx.db.scalars(select(Email.text_body).where(Email.kind == "invitation")).one()
    make_current(company.id)
    return company, letter
