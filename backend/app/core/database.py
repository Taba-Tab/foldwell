"""Database connections, one pool per role.

Every session that works for a company tells PostgreSQL the company at the start of each transaction. The setting ends
with the transaction, so a connection that goes back into the pool remembers nothing. Row level security then hides all
rows of other companies, and for the portal role all rows of other customers.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, SessionTransaction

from app.core.settings import get_settings


class Role(StrEnum):
    OWNER = "owner"  # owns the tables, runs migrations, never serves requests
    APP = "app"  # website, office, crew and jobs, sees one company at a time
    PORTAL = "portal"  # customer portal, sees one customer of one company
    CLEANER = "cleaner"  # may only delete copies that have ended


def address(role: Role) -> str:
    settings = get_settings()
    url = make_url(getattr(settings, f"database_{role}_url").get_secret_value())
    if settings.database_name:
        url = url.set(database=settings.database_name)
    return url.render_as_string(hide_password=False)


@lru_cache
def get_engine(role: Role) -> Engine:
    """Every connection works in UTC, whatever the time zone of the server is."""
    size = {Role.APP: get_settings().pool_size, Role.PORTAL: 5}.get(role, 1)
    return create_engine(
        address(role),
        pool_pre_ping=True,
        pool_size=size,
        max_overflow=size,
        pool_timeout=15,
        connect_args={"options": "-c timezone=UTC", "connect_timeout": 5},
    )


def forget_engines() -> None:
    """Closes all pools. Tests need this when they switch to another database."""
    for role in Role:
        if get_engine.cache_info().currsize:
            get_engine(role).dispose()
    get_engine.cache_clear()


ENTER = text("SELECT set_config('app.workspace_id', :workspace, true), set_config('app.customer_id', :customer, true)")


@event.listens_for(Session, "after_begin")
def enter_company(session: Session, transaction: SessionTransaction, connection: Connection) -> None:
    workspace = session.info.get("workspace_id")
    if workspace is not None and not transaction.nested:
        customer = session.info.get("customer_id")
        connection.execute(ENTER, {"workspace": str(workspace), "customer": "" if customer is None else str(customer)})


def open_session(role: Role, workspace_id: UUID | None = None, customer_id: int | None = None) -> Session:
    info: dict[Any, Any] = {"workspace_id": workspace_id, "customer_id": customer_id}
    return Session(get_engine(role), expire_on_commit=False, info=info)


@contextmanager
def company_session(workspace_id: UUID | None, role: Role = Role.APP, customer_id: int | None = None) -> Iterator[Session]:
    """One transaction for one company. It is saved at the end, or undone when something goes wrong."""
    with open_session(role, workspace_id, customer_id) as db, db.begin():
        yield db
