"""Migrations run as the role that owns the tables, with the same models as the application."""

from sqlalchemy import NullPool, create_engine

from alembic import context
from app.core.database import Role, address
from app.models import Base

with create_engine(address(Role.OWNER), poolclass=NullPool).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_server_default=True)
    with context.begin_transaction():
        context.run_migrations()
