"""Builds the demo company for one day. The result is always the same for the same day."""

from datetime import date
from threading import Thread
from threading import enumerate as enumerate_threads

from sqlalchemy import func, select

from app.core.clock import local_day, utc_now
from app.core.database import Role, open_session
from app.core.logs import log
from app.core.settings import get_settings
from app.data.company import write_basics, write_team
from app.models import WorkspaceKind
from app.services.checks import differences
from app.services.context import CompanyFacts, work_in
from app.services.story import play_story
from app.services.workspaces import create_company, is_too_old, make_current, shared_company

BUILDER = "demo-builder"
BUILD_LOCK = 5_061_126  # any number, as long as nothing else in this database uses it


def build_company(day: date | None = None, with_story: bool = True) -> CompanyFacts:
    """A complete new demo company. Visitors see it only when it is finished and everything in it adds up."""
    day = day or local_day(utc_now())
    company = create_company(WorkspaceKind.DEMO, day)
    with work_in(company) as ctx:
        write_basics(ctx)
        write_team(ctx)
    if with_story:
        company = play_story(company, day)
        with work_in(company) as ctx:
            wrong = differences(ctx)
        if wrong:
            raise RuntimeError(f"The demo company does not add up: {'; '.join(wrong[:5])}")
    make_current(company.id)
    log.info("The demo company was built for %s", day)
    return company


def rebuild_if_old() -> bool:
    """All dates of the demo are relative to today, so every night needs a new company. Only one process builds it."""
    with open_session(Role.APP) as db, db.begin():
        if not is_too_old(shared_company()) or not db.scalar(select(func.pg_try_advisory_xact_lock(BUILD_LOCK))):
            return False
        build_company()
    return True


def keep_fresh() -> None:
    """The worker calls this every minute. The build runs beside it, and visitors keep the old company until the new one is ready."""
    if get_settings().demo_mode and is_too_old(shared_company()) and not any(thread.name == BUILDER for thread in enumerate_threads()):
        Thread(target=rebuild_if_old, name=BUILDER, daemon=True).start()
