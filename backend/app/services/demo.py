"""Builds the demo company for one day. The result is always the same for the same day."""

from datetime import date

from app.core.clock import local_day, utc_now
from app.core.logs import log
from app.data.company import write_basics, write_team
from app.models import WorkspaceKind
from app.services.context import CompanyFacts, work_in
from app.services.workspaces import create_company, is_too_old, make_current, shared_company


def build_company(day: date | None = None) -> CompanyFacts:
    """A complete new demo company. Visitors see it only when it is finished."""
    company = create_company(WorkspaceKind.DEMO, day or local_day(utc_now()))
    with work_in(company) as ctx:
        write_basics(ctx)
        write_team(ctx)
    make_current(company.id)
    log.info("The demo company was built for %s", day or local_day(utc_now()))
    return company


def rebuild_if_old() -> bool:
    """At the start of the app and every night: all dates of the demo are relative to today."""
    if not is_too_old(shared_company()):
        return False
    build_company()
    return True
