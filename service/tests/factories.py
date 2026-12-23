"""Rows the agent would normally write, inserted as the database superuser for tests."""

from datetime import UTC, datetime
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


def insert_event(
    postgresql: Connection, run_id: UUID, seq: int, payload: dict[str, Any], type: str = "message"
) -> None:
    """Insert one entry of a run's log."""
    postgresql.execute(
        "INSERT INTO management.run_events (run_id, seq, type, payload) VALUES (%s, %s, %s, %s)",
        [run_id, seq, type, Jsonb(payload)],
    )
    postgresql.commit()


def insert_approval(postgresql: Connection, run_id: UUID, **overrides: Any) -> UUID:
    """Insert an approval that waits for a decision."""
    values: dict[str, Any] = {
        "run_id": run_id,
        "interrupt": {},
        "expires_at": datetime(2100, 1, 1, tzinfo=UTC),
    }
    return insert_row(postgresql, "approvals", values | overrides)


def insert_operation(postgresql: Connection, run_id: UUID, seq: int, **overrides: Any) -> UUID:
    """Insert a proposed operation of a run."""
    values: dict[str, Any] = {
        "run_id": run_id,
        "seq": seq,
        "tool_call_id": f"call_{seq}",
        "kind": "create_table",
        "args": {},
        "args_digest": "",
        "status": "proposed",
    }
    return insert_row(postgresql, "operations", values | overrides)


def insert_data_table(
    postgresql: Connection, name: str, title: str, columns: dict[str, str], **overrides: Any
) -> UUID:
    """Describe an extracted table whose columns hold text, given as names and titles."""
    values = {"name": name, "title": title, "description": "", "visibility": "all"}
    table_id = insert_row(postgresql, "data_tables", values | overrides)
    for ordinal, (column, column_title) in enumerate(columns.items(), start=1):
        described = {
            "table_id": table_id,
            "name": column,
            "title": column_title,
            "description": "",
            "json_type": "string",
            "sql_type": "TEXT",
            "nullable": True,
            "is_primary_key": ordinal == 1,
            "ordinal": ordinal,
        }
        insert_row(postgresql, "data_columns", described)
    return table_id


def value_of(postgresql: Connection, query: str, *parameters: Any) -> Any:
    """Return the first column of the first row a query finds, or None."""
    row = postgresql.execute(query, list(parameters)).fetchone()
    postgresql.commit()
    return row[0] if row else None
