"""The migrations build the management schema that the models describe (architecture §4)."""

import pytest
from psycopg import errors

from alembic import command
from tests.conftest import ConnectAs, Connection, alembic_config

AGENT_TABLES = {
    "approvals",
    "data_columns",
    "data_tables",
    "files",
    "notifications",
    "operations",
    "rollbacks",
    "row_changes",
    "run_events",
    "runs",
    "schema_changes",
    "sources",
}


def _tables(postgresql: Connection) -> set[str]:
    rows = postgresql.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'management'"
    ).fetchall()
    postgresql.commit()  # ends the read, so that migrations aren't kept waiting
    return {name for (name,) in rows}


def test_the_models_and_the_migrations_agree(postgresql: Connection) -> None:
    command.check(alembic_config(postgresql.info))


def test_the_agents_tables_are_not_taken_for_drift(
    postgresql: Connection, connect_as: ConnectAs
) -> None:
    connect_as("fumbo_agent").execute("CREATE TABLE data.rates (day date PRIMARY KEY)")

    command.check(alembic_config(postgresql.info))


def test_the_migrations_can_be_undone_and_run_again(postgresql: Connection) -> None:
    config = alembic_config(postgresql.info)
    before = _tables(postgresql)

    command.downgrade(config, "base")
    assert _tables(postgresql) == {"alembic_version"}
    types = postgresql.execute(
        "SELECT typname FROM pg_type"
        " WHERE typtype = 'e' AND typnamespace = 'management'::regnamespace"
    ).fetchall()
    postgresql.commit()
    assert types == []

    command.upgrade(config, "head")
    assert _tables(postgresql) == before


def test_the_system_settings_are_one_row_from_the_start(connect_as: ConnectAs) -> None:
    service = connect_as("fumbo_service")

    assert service.execute("SELECT count(*) FROM management.system_settings").fetchone() == (1,)
    with pytest.raises(errors.CheckViolation):
        service.execute("INSERT INTO management.system_settings (id) VALUES (2)")


def test_a_second_superuser_is_refused(connect_as: ConnectAs) -> None:
    service = connect_as("fumbo_service")
    insert = (
        "INSERT INTO management.users (email, password_hash, role) VALUES (%s, 'x', 'superuser')"
    )
    service.execute(insert, ["first@example.com"])

    with pytest.raises(errors.UniqueViolation):
        service.execute(insert, ["second@example.com"])


def _privileges(postgresql: Connection, role: str) -> dict[str, set[str]]:
    """Return what a role may do to each whole table of the management schema."""
    granted: dict[str, set[str]] = {}
    for table in sorted(_tables(postgresql) - {"alembic_version"}):
        for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES"):
            row = postgresql.execute(
                "SELECT has_table_privilege(%s, 'management.' || %s, %s)", [role, table, privilege]
            ).fetchone()
            if row == (True,):
                granted.setdefault(table, set()).add(privilege)
    return granted


def test_the_service_reads_and_writes_every_table(postgresql: Connection) -> None:
    tables = _tables(postgresql) - {"alembic_version"}

    assert _privileges(postgresql, "fumbo_service") == {
        table: {"SELECT", "INSERT", "UPDATE", "DELETE"} for table in tables
    }


def test_the_service_cannot_change_the_schema(connect_as: ConnectAs) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        connect_as("fumbo_service").execute("CREATE TABLE management.extra (id int)")


def test_the_agent_has_exactly_the_grants_of_the_architecture(postgresql: Connection) -> None:
    expected = {table: {"SELECT", "INSERT", "UPDATE"} for table in AGENT_TABLES}
    expected["runs"] = expected["runs"] | {"REFERENCES"}
    expected["system_settings"] = {"SELECT"}
    expected["tasks"] = {"SELECT"}

    assert _privileges(postgresql, "fumbo_agent") == expected


def test_the_agent_can_only_update_the_schedule_of_a_task(postgresql: Connection) -> None:
    rows = postgresql.execute(
        "SELECT attname FROM pg_attribute WHERE attrelid = 'management.tasks'::regclass"
        " AND attnum > 0 AND has_column_privilege('fumbo_agent', attrelid, attnum, 'UPDATE')"
    ).fetchall()

    assert {name for (name,) in rows} == {"next_run_at", "last_run_number"}


def test_the_agent_cannot_read_password_hashes(connect_as: ConnectAs) -> None:
    agent = connect_as("fumbo_agent")
    agent.execute("SELECT id, email, role, is_active FROM management.users")

    with pytest.raises(errors.InsufficientPrivilege):
        agent.execute("SELECT password_hash FROM management.users")


def test_the_reader_cannot_see_the_management_schema(connect_as: ConnectAs) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        connect_as("fumbo_reader").execute("SELECT * FROM management.users")
