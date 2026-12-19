"""Rows the service would normally write, inserted as the database superuser for tests."""

from typing import Any
from uuid import UUID, uuid4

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
        "name": f"Task {uuid4().hex[:8]}",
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


def insert_user(postgresql: Connection, email: str, role: str, *, is_active: bool = True) -> UUID:
    """Insert a user with an unusable password hash."""
    return insert_row(
        postgresql,
        "users",
        {"email": email, "password_hash": "x", "role": role, "is_active": is_active},
    )


def insert_file(postgresql: Connection, path: str, **overrides: Any) -> UUID:
    """Insert a watched file record at `path`, relative to the files root."""
    values: dict[str, Any] = {
        "origin": "watched",
        "path": path,
        "original_name": path.rsplit("/", 1)[-1],
        "sha256": "0" * 64,
        "size_bytes": 1,
    }
    return insert_row(postgresql, "files", values | overrides)


def update_settings(postgresql: Connection, **values: Any) -> None:
    """Change columns of the single system settings row."""
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(name), sql.Placeholder()) for name in values
    )
    postgresql.execute(
        sql.SQL("UPDATE management.system_settings SET {}").format(assignments),
        list(values.values()),
    )
    postgresql.commit()
