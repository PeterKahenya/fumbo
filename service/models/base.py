"""What every management table shares (architecture §4.2)."""

from datetime import datetime
from typing import Annotated, Any, TypeAliasType, get_args
from uuid import UUID

from sqlalchemy import DateTime, Enum, MetaData, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, mapped_column

SCHEMA = "management"

# The names PostgreSQL itself gives, so that every constraint has a predictable name.
NAMING_CONVENTION = {
    "pk": "%(table_name)s_pkey",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
    "ck": "%(table_name)s_%(constraint_name)s",
}


class Base(DeclarativeBase):
    """The base of the management tables. These models are their single definition."""

    # Read back what PostgreSQL fills in straight away: an async session can't do it later.
    __mapper_args__ = {"eager_defaults": True}  # noqa: RUF012 - SQLAlchemy reads it from the class

    metadata = MetaData(schema=SCHEMA, naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy reads it from the class
        str: Text(),
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB(),
        list[Any]: JSONB(),
    }


type NewId = Annotated[UUID, mapped_column(primary_key=True, server_default=text("uuidv7()"))]
"""A primary key that PostgreSQL fills in. UUIDv7s sort by when they were made."""

type CreatedAt = Annotated[datetime, mapped_column(server_default=func.now())]
"""A time that defaults to the start of the transaction."""

type UpdatedAt = Annotated[datetime, mapped_column(server_default=func.now(), onupdate=func.now())]
"""A time that every change made through the ORM moves on."""


def pg_enum(alias: TypeAliasType, name: str) -> Enum:
    """Map a `Literal` type alias to the PostgreSQL enum called `name`.

    The migrations create the enums themselves, because some are used by several tables.
    """
    values: tuple[str, ...] = get_args(alias.__value__)
    return Enum(*values, name=name, schema=SCHEMA, create_type=False)
