"""Tests run against a real PostgreSQL server. Each process of pytest-xdist gets its own database.

The database is a clone of a template with all tables and one small company. Every test gets its own copy of this company,
in the same way as a visitor of the demo gets one.
"""

import os
import shutil
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from time import sleep

import psycopg
import pytest
from psycopg import sql
from sqlalchemy.engine import make_url

# Two runs of pytest at the same time do not disturb each other. The processes of one run take the number over from the first one.
RUN = os.environ.setdefault("FOLDWELL_TEST_RUN", str(os.getpid()))
PROCESS = os.environ.get("PYTEST_XDIST_WORKER", "main")
TEMPLATE = f"foldwell_test_{RUN}_template"
DATABASE = f"foldwell_test_{RUN}_{PROCESS}"
FILES = Path(tempfile.gettempdir()) / f"foldwell-test-files-{RUN}-{PROCESS}"

os.environ |= {
    "DATABASE_NAME": DATABASE, "WORKER": "false", "FILES_FOLDER": str(FILES), "PAYMENT_PROVIDER": "simulator", "AI_PROVIDER": "rules",
    "EMAIL_PROVIDER": "outbox", "DEMO_MODE": "true", "ALLOW_TEST_CLOCK": "true", "DEMO_COPIES_TOTAL": "100000", "SITE_URL": "http://testserver",
}  # fmt: skip
os.environ |= {
    f"LIMIT_{name}": "100000"
    for name in ("SIGN_INS", "LINKS", "MESSAGES", "PLANS", "SAVED_PLANS", "BOOKINGS", "UPLOADS", "QUESTIONS", "PROOF_RUNS", "PROOF_RUNS_TOTAL")
}
os.environ["DEMO_COPIES_PER_VISITOR"] = "100000"

from app.core.clock import local_day, utc_now
from app.core.database import Role, address, forget_engines
from app.core.settings import get_settings
from app.services.context import CompanyFacts, Context, work_in


def owner_connection(name: str = "") -> psycopg.Connection:
    """The owner of the tables may also create and drop the databases of the tests."""
    url = make_url(address(Role.OWNER)).set(drivername="postgresql", database="postgres")
    return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True, application_name=name or "foldwell tests")


def drop(connection: psycopg.Connection, name: str) -> None:
    """PostgreSQL may be tidying up this database at the same moment. Nobody but itself may stop that, so we wait until it is done."""
    for pause in (0.2, 0.5, 1, 2, 4, 0):
        try:
            connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
            return
        except psycopg.errors.InsufficientPrivilege:
            if not pause:
                raise
            sleep(pause)


def recreate(name: str, template: str = "template1") -> None:
    with owner_connection() as connection:
        drop(connection, name)
        connection.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(sql.Identifier(name), sql.Identifier(template)))


LIVING = pytest.StashKey[psycopg.Connection]()


def build_template() -> None:
    from alembic.config import Config

    from alembic import command
    from app.data.company import write_basics, write_team
    from app.models import WorkspaceKind
    from app.services.workspaces import create_company, make_current

    recreate(TEMPLATE)
    os.environ["DATABASE_NAME"] = TEMPLATE
    get_settings.cache_clear()
    forget_engines()
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.attributes["quiet"] = True
    command.upgrade(config, "head")
    company = create_company(WorkspaceKind.DEMO, local_day(utc_now()))
    with work_in(company) as ctx:
        write_basics(ctx)
        write_team(ctx)
    make_current(company.id)
    forget_engines()
    os.environ["DATABASE_NAME"] = DATABASE
    get_settings.cache_clear()


def drop_lost_databases() -> None:
    """A run that was stopped leaves its databases behind. Every living run keeps one connection that carries its number."""
    with owner_connection() as connection:
        living = {name for (name,) in connection.execute("SELECT application_name FROM pg_stat_activity WHERE application_name LIKE 'foldwell run %'")}
        for (name,) in connection.execute("SELECT datname FROM pg_database WHERE datname LIKE 'foldwell\\_test\\_%'").fetchall():
            if f"foldwell run {name.split('_')[2]}" not in living:
                drop(connection, name)


def pytest_configure(config: pytest.Config) -> None:
    """Runs once, before the processes start."""
    if not hasattr(config, "workerinput") and not config.option.collectonly:
        config.stash[LIVING] = owner_connection(f"foldwell run {RUN}")
        drop_lost_databases()
        build_template()


def pytest_unconfigure(config: pytest.Config) -> None:
    if LIVING in config.stash:
        config.stash[LIVING].close()
        drop_lost_databases()


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    recreate(DATABASE, TEMPLATE)
    FILES.mkdir(exist_ok=True)
    yield
    forget_engines()
    with owner_connection() as connection:
        drop(connection, DATABASE)
    shutil.rmtree(FILES, ignore_errors=True)


@pytest.fixture
def company() -> CompanyFacts:
    """A company of its own for one test, without any orders."""
    from app.services.workspaces import make_copy

    return make_copy()


@pytest.fixture
def ctx(company: CompanyFacts) -> Iterator[Context]:
    with work_in(company) as context:
        yield context


@pytest.fixture
def set_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., None]]:
    """Changes settings for one test."""

    def change(**values: object) -> None:
        for name, value in values.items():
            monkeypatch.setenv(name, str(value))
        get_settings.cache_clear()

    yield change
    monkeypatch.undo()
    get_settings.cache_clear()
