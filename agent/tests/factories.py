"""Rows the service would normally write, inserted as the database superuser for tests."""

from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import sql

from tests.conftest import Connection


def insert_row(postgresql: Connection, table: str, values: dict[str, Any]) -> UUID:
    """Insert one row into a management table, commit it, and return its id."""
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier("management", table),
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(sql.Placeholder() * len(values)),
    )
    row = postgresql.execute(query, list(values.values())).fetchone()
    postgresql.commit()
    assert row is not None
    return UUID(str(row[0]))


def insert_task(postgresql: Connection, **overrides: Any) -> UUID:
    """Insert an enabled one-off web page task; `overrides` replace any column."""
    values: dict[str, Any] = {
        "name": f"Task {datetime.now().timestamp()}",  # noqa: DTZ005 - only needs to be unique
        "source": "web_page",
        "source_url": "https://example.com/rates",
        "trigger": "one_off",
    }
    return insert_row(postgresql, "tasks", values | overrides)


def insert_run(postgresql: Connection, task_id: UUID, **overrides: Any) -> UUID:
    """Insert a queued one-off run of `task_id`, numbered from the task like the service does."""
    row = postgresql.execute(
        "UPDATE management.tasks SET last_run_number = last_run_number + 1 "
        "WHERE id = %s RETURNING last_run_number",
        [task_id],
    ).fetchone()
    assert row is not None
    values: dict[str, Any] = {"task_id": task_id, "number": row[0], "trigger": "one_off"}
    return insert_row(postgresql, "runs", values | overrides)
