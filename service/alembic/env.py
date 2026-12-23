"""Run the migrations as `fumbo_owner`, on the management schema only (architecture §4.1)."""

import os
from typing import Any

from sqlalchemy import create_engine, pool

from alembic import context
from models import Base
from models.base import SCHEMA


def _include_name(name: str | None, type_: str, parent_names: Any) -> bool:
    """Compare only the management schema: the agent's tables aren't drift."""
    return type_ != "schema" or name == SCHEMA


def _run_migrations() -> None:
    # The tests pass the address in; everywhere else it's the migrate step's own variable.
    url = context.config.attributes.get("url") or os.environ["MIGRATION_DATABASE_URL"]
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_schemas=True,
            include_name=_include_name,
            version_table_schema=SCHEMA,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


_run_migrations()
