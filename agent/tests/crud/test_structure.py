"""Applying structure changes to the data store (architecture §4.4, §5.6, plan F8.2)."""

import threading
import time
from collections.abc import Callable, Iterator
from typing import Any
from uuid import UUID

import pytest
from psycopg.errors import LockNotAvailable
from sqlalchemy import Connection as SAConnection
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

import crud.structure
from crud.ddl import StructureError
from crud.locks import lock_rows, lock_structure
from crud.schema_description import find_drift, load_schema
from crud.structure import change_structure
from runtime import Runtime, Work, unit_of_work
from schema.operations import parse_operation
from tests.conftest import ConnectAs, Connection
from tests.factories import insert_run, insert_task, update_settings
from tests.structure_helpers import (
    CURRENCIES_TABLE,
    apply,
    create_example_tables,
)

type Lock = Callable[[SAConnection], None]


@pytest.fixture
def run_id(postgresql: Connection) -> UUID:
    """A running run to make the changes as."""
    return insert_run(postgresql, insert_task(postgresql), status="running")


def _exists(postgresql: Connection, schema: str, table: str) -> bool:
    row = postgresql.execute("SELECT to_regclass(%s) IS NOT NULL", [f"{schema}.{table}"]).fetchone()
    assert row is not None
    return bool(row[0])


def _insert_currency(connect_as: ConnectAs, run_id: UUID, *codes: str) -> None:
    agent = connect_as("fumbo_agent")
    for code in codes:
        agent.execute("INSERT INTO data.currencies (code, _run_id) VALUES (%s, %s)", [code, run_id])


# --- One transaction -----------------------------------------------------------------------


def test_creating_a_table_creates_it_describes_it_and_journals_it(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    result = apply(runtime, run_id, "create_table", CURRENCIES_TABLE)

    assert _exists(postgresql, "data", "currencies")
    described = postgresql.execute(
        "SELECT name, title, created_by_run_id FROM management.data_tables WHERE id = %s",
        [result.table_id],
    ).fetchone()
    assert described == ("currencies", "Currencies", run_id)
    journal = postgresql.execute(
        "SELECT change, run_id, patch, inverse_patch, ddl, inverse_ddl "
        "FROM management.schema_changes WHERE table_id = %s",
        [result.table_id],
    ).fetchone()
    assert journal is not None
    change, journal_run, patch, inverse_patch, ddl, inverse_ddl = journal
    assert (change, journal_run) == ("create_table", run_id)
    assert patch[0]["op"] == "add"
    assert patch[0]["path"] == "/properties/currencies"
    assert inverse_patch == [{"op": "remove", "path": "/properties/currencies"}]
    assert 'CREATE TABLE "data"."currencies"' in ddl
    assert inverse_ddl == 'DROP TABLE "data"."currencies"'


def test_the_reader_can_read_a_table_the_agent_creates(
    runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)

    assert connect_as("fumbo_reader").execute(
        "SELECT count(*) FROM data.currencies"
    ).fetchone() == (0,)


def test_a_failure_after_the_ddl_leaves_no_trace(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    def fail(work: Work, result: object) -> None:
        raise RuntimeError("injected")

    with pytest.raises(RuntimeError, match="injected"):
        change_structure(
            runtime, run_id, parse_operation("create_table", CURRENCIES_TABLE), on_applied=fail
        )

    assert not _exists(postgresql, "data", "currencies")
    assert postgresql.execute("SELECT count(*) FROM management.data_tables").fetchone() == (0,)
    assert postgresql.execute("SELECT count(*) FROM management.schema_changes").fetchone() == (0,)


@pytest.mark.parametrize("visibility", ["all", "granted"])
def test_a_new_tables_visibility_comes_from_the_setting_when_it_is_created(
    postgresql: Connection, runtime: Runtime, run_id: UUID, visibility: str
) -> None:
    update_settings(postgresql, new_table_visibility=visibility)

    result = apply(runtime, run_id, "create_table", CURRENCIES_TABLE)

    row = postgresql.execute(
        "SELECT visibility FROM management.data_tables WHERE id = %s", [result.table_id]
    ).fetchone()
    assert row == (visibility,)


# --- The live schema description -----------------------------------------------------------


def test_creating_a_table_that_now_exists_says_so_and_changes_nothing(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)

    with pytest.raises(StructureError, match="already exists"):
        apply(runtime, run_id, "create_table", CURRENCIES_TABLE)

    assert postgresql.execute("SELECT count(*) FROM management.schema_changes").fetchone() == (1,)


def test_a_removed_column_cannot_be_referred_to(runtime: Runtime, run_id: UUID) -> None:
    create_example_tables(runtime, run_id)
    apply(
        runtime,
        run_id,
        "remove_column",
        {"op": "remove", "path": "/properties/exchange_rates/items/properties/kes_per_unit"},
    )

    with pytest.raises(StructureError, match="no column kes_per_unit"):
        apply(
            runtime,
            run_id,
            "change_column",
            {
                "op": "move",
                "from": "/properties/exchange_rates/items/properties/kes_per_unit",
                "path": "/properties/exchange_rates/items/properties/rate",
            },
        )


def test_a_required_column_cannot_be_added_to_a_table_with_rows(
    runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)
    _insert_currency(connect_as, run_id, "USD")

    with pytest.raises(StructureError, match="has rows"):
        apply(
            runtime,
            run_id,
            "add_column",
            {
                "op": "add",
                "path": "/properties/currencies/items/properties/name",
                "value": {
                    "type": "string",
                    "title": "Name",
                    "description": "Name.",
                    "x-nullable": False,
                },
            },
        )


def test_an_optional_column_can_be_added_to_a_table_with_rows(
    postgresql: Connection, runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)
    _insert_currency(connect_as, run_id, "USD")

    apply(
        runtime,
        run_id,
        "add_column",
        {
            "op": "add",
            "path": "/properties/currencies/items/properties/name",
            "value": {"type": "string", "title": "Name", "description": "Name."},
        },
    )

    assert postgresql.execute("SELECT code, name FROM data.currencies").fetchall() == [
        ("USD", None)
    ]


def test_a_type_change_converts_the_values_and_archives_the_old_ones(
    postgresql: Connection, runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    create_example_tables(runtime, run_id)
    _insert_currency(connect_as, run_id, "USD")
    connect_as("fumbo_agent").execute(
        "INSERT INTO data.exchange_rates (currency, observation_date, kes_per_unit, _run_id) "
        "VALUES ('USD', '2026-12-18', 129.5249, %s)",
        [run_id],
    )

    result = apply(
        runtime,
        run_id,
        "change_column",
        {
            "op": "replace",
            "path": "/properties/exchange_rates/items/properties/kes_per_unit",
            "value": {
                "type": "number",
                "title": "KES per unit",
                "description": "Mean rate in Kenyan shillings.",
                "x-sql-type": "NUMERIC(8,2)",
            },
        },
    )

    assert postgresql.execute("SELECT kes_per_unit::text FROM data.exchange_rates").fetchone() == (
        "129.52",
    )
    archive = result.archive_ref
    assert archive is not None
    assert postgresql.execute(f"SELECT kes_per_unit::text FROM {archive}").fetchone() == (
        "129.5249",
    )


def test_a_value_that_will_not_convert_fails_the_change_in_plain_words(
    postgresql: Connection, runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)
    _insert_currency(connect_as, run_id, "USD")

    with pytest.raises(StructureError, match="PostgreSQL refused the change"):
        apply(
            runtime,
            run_id,
            "change_column",
            {
                "op": "replace",
                "path": "/properties/currencies/items/properties/code",
                "value": {
                    "type": "integer",
                    "title": "Code",
                    "description": "ISO 4217 currency code.",
                    "x-nullable": False,
                    "x-primary-key": True,
                },
            },
        )

    assert postgresql.execute("SELECT count(*) FROM management.schema_changes").fetchone() == (1,)


def test_removing_a_table_moves_it_to_the_archive_and_frees_its_name(
    postgresql: Connection, runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)
    _insert_currency(connect_as, run_id, "USD")

    result = apply(
        runtime, run_id, "remove_table", {"op": "remove", "path": "/properties/currencies"}
    )
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)

    assert result.archive_ref is not None
    assert postgresql.execute(f"SELECT code FROM {result.archive_ref}").fetchall() == [("USD",)]
    assert postgresql.execute("SELECT count(*) FROM data.currencies").fetchone() == (0,)
    removed = postgresql.execute(
        "SELECT removed_at IS NOT NULL FROM management.data_tables WHERE id = %s", [result.table_id]
    ).fetchone()
    assert removed == (True,)


def test_renaming_a_referenced_table_keeps_the_reference(runtime: Runtime, run_id: UUID) -> None:
    create_example_tables(runtime, run_id)

    apply(
        runtime,
        run_id,
        "change_table",
        {"op": "move", "from": "/properties/currencies", "path": "/properties/iso_currencies"},
    )

    with unit_of_work(runtime) as work:
        schema = load_schema(work.connection, work.tables)
    currency = schema["exchange_rates"].column("currency")
    assert currency is not None
    assert currency.references is not None
    assert currency.references.table == "iso_currencies"


def test_structure_changes_return_the_changed_tables_description(
    runtime: Runtime, run_id: UUID
) -> None:
    result = apply(runtime, run_id, "create_table", CURRENCIES_TABLE)

    assert result.description["name"] == "currencies"
    assert result.description["items"]["properties"]["code"]["x-primary-key"] is True


# --- Drift ---------------------------------------------------------------------------------


def test_there_is_no_drift_after_any_sequence_of_tool_calls(runtime: Runtime, run_id: UUID) -> None:
    create_example_tables(runtime, run_id)
    steps: list[tuple[str, dict[str, Any]]] = [
        (
            "add_column",
            {
                "op": "add",
                "path": "/properties/currencies/items/properties/name",
                "value": {"type": "string", "title": "Name", "description": "Name."},
            },
        ),
        (
            "change_column",
            {
                "op": "move",
                "from": "/properties/currencies/items/properties/name",
                "path": "/properties/currencies/items/properties/label",
            },
        ),
        (
            "change_column",
            {
                "op": "replace",
                "path": "/properties/exchange_rates/items/properties/kes_per_unit",
                "value": {
                    "type": "number",
                    "title": "KES",
                    "description": "KES.",
                    "x-nullable": False,
                },
            },
        ),
        (
            "change_table",
            {"op": "move", "from": "/properties/exchange_rates", "path": "/properties/rates"},
        ),
        (
            "remove_column",
            {"op": "remove", "path": "/properties/currencies/items/properties/label"},
        ),
    ]
    for tool, payload in steps:
        apply(runtime, run_id, tool, payload)

    with runtime.database.engine.connect() as connection:
        assert find_drift(connection, runtime.database.tables) == []


def test_drift_lists_a_change_made_outside_the_tools(
    runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    create_example_tables(runtime, run_id)
    agent = connect_as("fumbo_agent")
    agent.execute("ALTER TABLE data.currencies ADD COLUMN sneaky text")
    agent.execute("ALTER TABLE data.exchange_rates ALTER COLUMN kes_per_unit TYPE numeric")
    agent.execute("CREATE TABLE data.stray (x int)")

    with runtime.database.engine.connect() as connection:
        drift = find_drift(connection, runtime.database.tables)

    assert drift == [
        "data.currencies.sneaky is in the database but not in the schema description.",
        "data.exchange_rates.kes_per_unit is numeric in the database "
        "but numeric(12,4) in the schema description.",
        "data.stray is in the database but not in the schema description.",
    ]


# --- Locks ---------------------------------------------------------------------------------


@pytest.fixture
def held(runtime: Runtime) -> Iterator[list[SAConnection]]:
    """Connections that hold their locks until the test ends."""
    connections: list[SAConnection] = []
    yield connections
    for connection in connections:
        connection.rollback()
        connection.close()


def _hold(runtime: Runtime, held: list[SAConnection], lock: Lock) -> None:
    connection = runtime.database.engine.connect()
    connection.begin()
    lock(connection)
    held.append(connection)


def _can_take(runtime: Runtime, lock: Lock) -> bool:
    with runtime.database.engine.connect() as connection, connection.begin():
        connection.execute(text("SET LOCAL lock_timeout = '100ms'"))
        try:
            lock(connection)
        except OperationalError as e:
            if isinstance(e.orig, LockNotAvailable):
                return False
            raise
    return True


def test_a_row_write_waits_for_a_structure_change(
    runtime: Runtime, held: list[SAConnection]
) -> None:
    _hold(runtime, held, lock_structure)

    assert _can_take(runtime, lock_rows) is False


def test_a_row_write_does_not_wait_for_another_row_write(
    runtime: Runtime, held: list[SAConnection]
) -> None:
    _hold(runtime, held, lock_rows)

    assert _can_take(runtime, lock_rows) is True
    assert _can_take(runtime, lock_structure) is False


def test_a_table_lock_held_briefly_elsewhere_is_waited_out(
    runtime: Runtime, run_id: UUID, connect_as: ConnectAs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(crud.structure, "DDL_LOCK_TIMEOUT_MS", 100)
    monkeypatch.setattr(crud.structure, "DDL_RETRY_BACKOFF_SECONDS", 0.2)
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)
    blocker = connect_as("fumbo_agent")
    blocker.autocommit = False
    blocker.execute("LOCK TABLE data.currencies IN ACCESS EXCLUSIVE MODE")
    threading.Timer(0.25, blocker.rollback).start()

    apply(
        runtime,
        run_id,
        "change_table",
        {"op": "replace", "path": "/properties/currencies/description", "value": "ISO codes."},
    )


def test_a_table_lock_held_too_long_fails_in_plain_words(
    runtime: Runtime, run_id: UUID, connect_as: ConnectAs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(crud.structure, "DDL_LOCK_TIMEOUT_MS", 50)
    monkeypatch.setattr(crud.structure, "DDL_RETRY_BACKOFF_SECONDS", 0.01)
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)
    blocker = connect_as("fumbo_agent")
    blocker.autocommit = False
    blocker.execute("LOCK TABLE data.currencies IN ACCESS EXCLUSIVE MODE")
    started = time.monotonic()

    with pytest.raises(StructureError, match="busy"):
        apply(
            runtime,
            run_id,
            "change_table",
            {"op": "replace", "path": "/properties/currencies/description", "value": "ISO codes."},
        )

    blocker.rollback()
    assert time.monotonic() - started < 5
