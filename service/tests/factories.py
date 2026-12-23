"""Rows the agent would normally write, inserted as the database superuser for tests."""

from typing import Any
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.types.json import Jsonb

from tests.conftest import Connection


def insert_row(postgresql: Connection, table: str, values: dict[str, Any]) -> UUID:
    """Insert one row into a management table, commit it, and return its id."""
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier("management", table),
        sql.SQL(", ").join(map(sql.Identifier, values)),
        sql.SQL(", ").join(sql.Placeholder() * len(values)),
    )
    stored = [Jsonb(v) if isinstance(v, dict | list) else v for v in values.values()]
    row = postgresql.execute(query, stored).fetchone()
    postgresql.commit()
    assert row is not None
    return UUID(str(row[0]))


def insert_task(postgresql: Connection, **overrides: Any) -> UUID:
    """Insert an enabled one-off web page task; `overrides` replace any column."""
    values: dict[str, Any] = {
        "name": f"Task {uuid4().hex[:8]}",
        "source": "web_page",
        "source_url": "https://www.example.com/rates",
        "trigger": "one_off",
    }
    return insert_row(postgresql, "tasks", values | overrides)


def insert_run(postgresql: Connection, task_id: UUID, **overrides: Any) -> UUID:
    """Insert a queued one-off run of `task_id`, numbered from the task."""
    row = postgresql.execute(
        "UPDATE management.tasks SET last_run_number = last_run_number + 1 "
        "WHERE id = %s RETURNING last_run_number",
        [task_id],
    ).fetchone()
    assert row is not None
    values: dict[str, Any] = {"task_id": task_id, "number": row[0], "trigger": "one_off"}
    return insert_row(postgresql, "runs", values | overrides)


def insert_file(postgresql: Connection, path: str, **overrides: Any) -> UUID:
    """Insert a watched file no task handles, at `path` relative to the files root."""
    values: dict[str, Any] = {
        "origin": "watched",
        "path": path,
        "original_name": path.rsplit("/", 1)[-1],
        "sha256": "0" * 64,
        "size_bytes": 1,
        "status": "unhandled",
    }
    return insert_row(postgresql, "files", values | overrides)


def value_of(postgresql: Connection, query: str, *parameters: Any) -> Any:
    """Return the first column of the first row a query finds, or None."""
    row = postgresql.execute(query, list(parameters)).fetchone()
    postgresql.commit()
    return row[0] if row else None
