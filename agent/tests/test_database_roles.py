"""The database roles and schemas of architecture §4.1, checked by connecting as each role."""

from decimal import Decimal

import psycopg
import pytest
from psycopg import errors

from tests.conftest import ConnectAs, Connection

REVOKED_FUNCTIONS = [
    "query_to_xml",
    "query_to_xmlschema",
    "query_to_xml_and_xmlschema",
    "table_to_xml",
    "table_to_xmlschema",
    "table_to_xml_and_xmlschema",
    "schema_to_xml",
    "schema_to_xmlschema",
    "schema_to_xml_and_xmlschema",
    "database_to_xml",
    "database_to_xmlschema",
    "database_to_xml_and_xmlschema",
    "cursor_to_xml",
    "cursor_to_xmlschema",
    "ts_stat",
]


@pytest.fixture
def rates(connect_as: ConnectAs) -> Connection:
    """A data table created by the agent, with one row. Returns the agent's connection."""
    agent = connect_as("fumbo_agent")
    agent.execute("CREATE TABLE data.rates (day date PRIMARY KEY, rate numeric)")
    agent.execute("INSERT INTO data.rates VALUES ('2026-12-18', 129.41)")
    return agent


def make_task(postgresql: Connection) -> str:
    """Insert a task as the database superuser, commit it, and return its id."""
    row = postgresql.execute(
        "INSERT INTO management.tasks (name, source, source_url, trigger)"
        " VALUES ('CBK weekly bulletin', 'web_page', 'https://www.centralbank.go.ke/', 'one_off')"
        " RETURNING id"
    ).fetchone()
    postgresql.commit()
    assert row is not None
    return str(row[0])


# --- The reader ---------------------------------------------------------------------------


@pytest.mark.usefixtures("rates")
def test_the_reader_can_read_a_table_the_agent_creates_without_an_extra_grant(
    connect_as: ConnectAs,
) -> None:
    reader = connect_as("fumbo_reader")

    assert reader.execute("SELECT rate FROM data.rates").fetchall() == [(Decimal("129.41"),)]


@pytest.mark.usefixtures("rates")
@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO data.rates VALUES ('2026-12-19', 1)",
        "UPDATE data.rates SET rate = 1",
        "DELETE FROM data.rates",
        "CREATE TABLE data.other (x int)",
    ],
)
def test_the_reader_cannot_change_anything(connect_as: ConnectAs, statement: str) -> None:
    reader = connect_as("fumbo_reader")

    with pytest.raises(errors.ReadOnlySqlTransaction):
        reader.execute(statement)


@pytest.mark.usefixtures("rates")
@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO data.rates VALUES ('2026-12-19', 1)",
        "UPDATE data.rates SET rate = 1",
        "DELETE FROM data.rates",
        "CREATE TABLE data.other (x int)",
    ],
)
def test_the_reader_cannot_change_anything_even_in_a_read_write_transaction(
    connect_as: ConnectAs, statement: str
) -> None:
    reader = connect_as("fumbo_reader")
    reader.autocommit = False
    reader.execute("SET TRANSACTION READ WRITE")

    with pytest.raises(errors.InsufficientPrivilege):
        reader.execute(statement)


@pytest.mark.usefixtures("rates")
def test_the_reader_must_name_the_schema_of_every_table(connect_as: ConnectAs) -> None:
    reader = connect_as("fumbo_reader")

    with pytest.raises(errors.UndefinedTable):
        reader.execute("SELECT * FROM rates")


def test_the_reader_cannot_read_management_tables(connect_as: ConnectAs) -> None:
    reader = connect_as("fumbo_reader")

    with pytest.raises(errors.InsufficientPrivilege):
        reader.execute("SELECT * FROM management.users")


@pytest.mark.parametrize(
    ("schema", "table"), [("data_archive", "old_rates"), ("langgraph", "checkpoints")]
)
def test_the_reader_cannot_read_the_agents_other_schemas(
    connect_as: ConnectAs, schema: str, table: str
) -> None:
    connect_as("fumbo_agent").execute(
        psycopg.sql.SQL("CREATE TABLE IF NOT EXISTS {} (x int)").format(
            psycopg.sql.Identifier(schema, table)
        )
    )
    reader = connect_as("fumbo_reader")

    with pytest.raises(errors.InsufficientPrivilege):
        reader.execute(
            psycopg.sql.SQL("SELECT * FROM {}").format(psycopg.sql.Identifier(schema, table))
        )


@pytest.mark.parametrize("function", REVOKED_FUNCTIONS)
def test_the_reader_cannot_call_functions_that_run_sql_or_dump_tables(
    postgresql: Connection, function: str
) -> None:
    rows = postgresql.execute(
        "SELECT has_function_privilege('fumbo_reader', p.oid, 'EXECUTE')"
        " FROM pg_proc p WHERE p.pronamespace = 'pg_catalog'::regnamespace AND p.proname = %s",
        (function,),
    ).fetchall()

    assert rows, f"{function} not found"
    assert not any(allowed for (allowed,) in rows)


def test_the_reader_is_refused_when_it_calls_query_to_xml(connect_as: ConnectAs) -> None:
    reader = connect_as("fumbo_reader")

    with pytest.raises(errors.InsufficientPrivilege):
        reader.execute("SELECT query_to_xml('SELECT 1', true, false, '')")


@pytest.mark.parametrize("view", ["pg_stats", "pg_stats_ext", "pg_stats_ext_exprs"])
def test_the_reader_cannot_read_column_statistics(connect_as: ConnectAs, view: str) -> None:
    reader = connect_as("fumbo_reader")

    with pytest.raises(errors.InsufficientPrivilege):
        reader.execute(psycopg.sql.SQL("SELECT * FROM {}").format(psycopg.sql.Identifier(view)))


# --- Schema ownership ---------------------------------------------------------------------


def test_each_schema_has_its_owner(postgresql: Connection) -> None:
    owners: dict[str, str] = dict(
        postgresql.execute(
            "SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace"
            " WHERE nspname IN ('management', 'data', 'data_archive', 'langgraph')"
        ).fetchall()
    )

    assert owners == {
        "management": "fumbo_owner",
        "data": "fumbo_agent",
        "data_archive": "fumbo_agent",
        "langgraph": "fumbo_agent",
    }


# --- The agent on management tables -------------------------------------------------------


def test_the_agent_can_read_who_to_notify(postgresql: Connection, connect_as: ConnectAs) -> None:
    postgresql.execute(
        "INSERT INTO management.users (email, password_hash, role)"
        " VALUES ('brian@example.com', 'hash', 'admin')"
    )
    postgresql.commit()
    agent = connect_as("fumbo_agent")

    rows = agent.execute("SELECT email, role, is_active FROM management.users").fetchall()

    assert rows == [("brian@example.com", "admin", True)]


def test_the_agent_cannot_read_password_hashes(connect_as: ConnectAs) -> None:
    agent = connect_as("fumbo_agent")

    with pytest.raises(errors.InsufficientPrivilege):
        agent.execute("SELECT password_hash FROM management.users")


def test_the_agent_can_read_the_settings(connect_as: ConnectAs) -> None:
    agent = connect_as("fumbo_agent")

    row = agent.execute(
        "SELECT watch_interval_seconds, approval_timeout_minutes FROM management.system_settings"
    ).fetchone()

    assert row == (60, 60)


def test_the_agent_can_move_a_tasks_schedule_and_run_number_on(
    postgresql: Connection, connect_as: ConnectAs
) -> None:
    task_id = make_task(postgresql)
    agent = connect_as("fumbo_agent")

    row = agent.execute(
        "UPDATE management.tasks SET last_run_number = last_run_number + 1, next_run_at = now()"
        " WHERE id = %s RETURNING last_run_number",
        (task_id,),
    ).fetchone()

    assert row == (1,)


def test_the_agent_cannot_change_a_tasks_definition(
    postgresql: Connection, connect_as: ConnectAs
) -> None:
    task_id = make_task(postgresql)
    agent = connect_as("fumbo_agent")

    with pytest.raises(errors.InsufficientPrivilege):
        agent.execute("UPDATE management.tasks SET name = 'x' WHERE id = %s", (task_id,))


def test_the_agent_can_record_runs_and_their_events(
    postgresql: Connection, connect_as: ConnectAs
) -> None:
    task_id = make_task(postgresql)
    agent = connect_as("fumbo_agent")

    run = agent.execute(
        "INSERT INTO management.runs (task_id, number, trigger) VALUES (%s, 1, 'one_off')"
        " RETURNING id",
        (task_id,),
    ).fetchone()
    assert run is not None
    agent.execute(
        "INSERT INTO management.run_events (run_id, seq, type, payload)"
        " VALUES (%s, 1, 'status', '{}')",
        (run[0],),
    )

    assert agent.execute("SELECT count(*) FROM management.run_events").fetchone() == (1,)


def test_the_agent_cannot_delete_runs(postgresql: Connection, connect_as: ConnectAs) -> None:
    make_task(postgresql)
    agent = connect_as("fumbo_agent")

    with pytest.raises(errors.InsufficientPrivilege):
        agent.execute("DELETE FROM management.runs")


def test_the_agent_can_reference_runs_from_its_data_tables(connect_as: ConnectAs) -> None:
    agent = connect_as("fumbo_agent")

    agent.execute(
        "CREATE TABLE data.rates (day date PRIMARY KEY,"
        " _run_id uuid NOT NULL REFERENCES management.runs (id))"
    )
