"""The base of all tables.

Every company table has the key (workspace_id, id), and every link between two of them contains the workspace.
So a private copy of a company keeps all ids, and the database itself refuses a link between two copies.
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum as PythonEnum
from enum import StrEnum
from typing import Annotated, Any, ClassVar
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Enum, ForeignKeyConstraint, MetaData, Numeric, Sequence, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMES = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMES)
    type_annotation_map: ClassVar = {
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
        datetime: DateTime(timezone=True),
        Decimal: Numeric(12, 2),
        str: Text,
        int: BigInteger,
        # Short words as text. Which words are allowed is written as a check constraint, see one_of below.
        PythonEnum: Enum(PythonEnum, native_enum=False, length=20, values_callable=lambda kind: [member.value for member in kind]),
    }


# One number range for all tables. The demo company takes its ids from here too, so new rows are always above them.
entity_ids = Sequence("entity_ids", metadata=Base.metadata)

Now = Annotated[datetime, mapped_column(server_default=func.now())]
Size = Annotated[Decimal, mapped_column(Numeric(8, 2))]


class CompanyRow:
    """A row that belongs to one company."""

    workspace_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[int] = mapped_column(BigInteger, entity_ids, primary_key=True, server_default=entity_ids.next_value(), autoincrement=False)


def link(column: str, table: str) -> ForeignKeyConstraint:
    """A link to another row of the same company."""
    return ForeignKeyConstraint(["workspace_id", column], [f"{table}.workspace_id", f"{table}.id"])


def company() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(["workspace_id"], ["workspace.id"])


def one_of(column: str, values: type[StrEnum]) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=f"{column}_known")
