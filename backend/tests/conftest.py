"""Tests run against a real PostgreSQL server. Each process of pytest-xdist gets its own database.

The database is a clone of a template with all tables and one small company. Every test gets its own copy of this company,
in the same way as a visitor of the demo gets one.
"""

import os
import shutil
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from sqlalchemy.engine import make_url

PROCESS = os.environ.get("PYTEST_XDIST_WORKER", "main")
TEMPLATE = "foldwell_test_template"
DATABASE = f"foldwell_test_{PROCESS}"
FILES = Path(tempfile.gettempdir()) / f"foldwell-test-files-{PROCESS}"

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


def owner_connection() -> psycopg.Connection:
    """The owner of the tables may also create and drop the databases of the tests."""
    url = make_url(address(Role.OWNER)).set(drivername="postgresql", database="postgres")
    return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True)


def recreate(name: str, template: str = "template1") -> None:
    with owner_connection() as connection:
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
        connection.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(sql.Identifier(name), sql.Identifier(template)))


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


def pytest_configure(config: pytest.Config) -> None:
    """Runs once, before the processes start."""
    if not hasattr(config, "workerinput") and not config.option.collectonly:
        build_template()


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    recreate(DATABASE, TEMPLATE)
    FILES.mkdir(exist_ok=True)
    yield
    forget_engines()
    with owner_connection() as connection:
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DATABASE)))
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
