"""Row tools: inserts with duplicates and revisions, reads, updates, deletes (§5.8, F9.2)."""

import json
import resource
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import event

from crud.rows import (
    FilterOp,
    RowError,
    RowFilter,
    SourceSection,
    apply_delete,
    apply_update,
    insert_rows,
    preview_delete,
    preview_update,
    query_data,
    search_rows,
    value_provenance,
)
from runtime import Runtime, unit_of_work
from tests.conftest import ConnectAs, Connection
from tests.factories import insert_run, insert_task
from tests.structure_helpers import apply, create_example_tables
from utils import CheckedSql

SECTIONS = [
    SourceSection(index=1, title="Exchange rates", pages=[2]),
    SourceSection(index=2, title="Interest rates", pages=[3, 4]),
]
USD_RATES = [
    {"currency": "USD", "observation_date": "2026-12-14", "kes_per_unit": 129.33},
    {"currency": "USD", "observation_date": "2026-12-15", "kes_per_unit": 129.41},
]


@pytest.fixture
def run_id(postgresql: Connection, runtime: Runtime) -> UUID:
    """A running run, with the §4.4 example tables and two currencies stored."""
    run = insert_run(postgresql, insert_task(postgresql), status="running")
    create_example_tables(runtime, run)
    with unit_of_work(runtime) as work:
        insert_rows(
            work,
            run,
            "currencies",
            [{"code": "USD"}, {"code": "EUR"}],
            section=1,
            sections=SECTIONS,
        )
    return run


def _insert(
    runtime: Runtime,
    run_id: UUID,
    rows: list[dict[str, Any]],
    table: str = "exchange_rates",
    section: int = 1,
) -> Any:
    with unit_of_work(runtime) as work:
        return insert_rows(work, run_id, table, rows, section=section, sections=SECTIONS)


def _rates(postgresql: Connection) -> list[tuple[Any, ...]]:
    return [
        tuple(row)
        for row in postgresql.execute(
            "SELECT currency, observation_date::text, kes_per_unit::text, _source_section "
            "FROM data.exchange_rates ORDER BY currency, observation_date"
        ).fetchall()
    ]


def _usd_filter() -> list[RowFilter]:
    return [RowFilter(column="currency", op="=", value="USD")]


# --- Inserts -------------------------------------------------------------------------------


def test_inserted_rows_carry_their_run_and_source_section(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    result = _insert(runtime, run_id, USD_RATES, section=2)

    assert result.inserted == 2
    assert _rates(postgresql) == [
        ("USD", "2026-12-14", "129.3300", 2),
        ("USD", "2026-12-15", "129.4100", 2),
    ]
    runs = postgresql.execute("SELECT DISTINCT _run_id FROM data.exchange_rates").fetchall()
    assert runs == [(run_id,)]


def test_a_section_the_source_does_not_have_is_refused(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="no section 3"):
        _insert(runtime, run_id, USD_RATES, section=3)


def test_inserting_the_same_rows_again_stores_nothing_and_counts_them(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)

    result = _insert(runtime, run_id, USD_RATES)

    assert (result.inserted, result.already_stored, result.revisions) == (0, 2, [])
    assert len(_rates(postgresql)) == 2


def test_a_stored_row_with_a_different_value_is_a_revision_candidate_and_is_not_written(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)

    result = _insert(
        runtime,
        run_id,
        [{"currency": "USD", "observation_date": "2026-12-14", "kes_per_unit": 129.5}],
    )

    assert result.revisions == [
        {
            "key": {"currency": "USD", "observation_date": "2026-12-14"},
            "column": "kes_per_unit",
            "stored": "129.3300",
            "new": "129.5000",
        }
    ]
    assert _rates(postgresql)[0][2] == "129.3300"


def test_a_value_missing_from_the_new_data_is_not_a_revision(
    runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)

    result = _insert(runtime, run_id, [{"currency": "USD", "observation_date": "2026-12-14"}])

    assert (result.already_stored, result.revisions) == (1, [])


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (
            {"currency": "USD", "observation_date": "2026-12-14", "colour": "red"},
            "no column colour.*add_column",
        ),
        ({"currency": "USD", "observation_date": "not a date"}, "observation_date.*date"),
        (
            {"currency": "USD", "observation_date": "2026-12-14", "kes_per_unit": "lots"},
            "kes_per_unit.*number",
        ),
        ({"currency": "USD"}, "observation_date needs a value"),
        ({"currency": "USD", "observation_date": "2026-12-14", "_run_id": "x"}, "system column"),
    ],
)
def test_a_bad_row_is_a_plain_tool_error_and_nothing_is_loaded(
    postgresql: Connection, runtime: Runtime, run_id: UUID, row: dict[str, Any], message: str
) -> None:
    with pytest.raises(RowError, match=message):
        _insert(runtime, run_id, [USD_RATES[0], row])

    assert _rates(postgresql) == []


def test_a_row_whose_reference_points_at_nothing_is_refused_plainly(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    with pytest.raises(RowError, match="refers to a row that isn't stored"):
        _insert(runtime, run_id, [{"currency": "XYZ", "observation_date": "2026-12-14"}])

    assert _rates(postgresql) == []


def test_unknown_tables_are_refused(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="no table nope"):
        _insert(runtime, run_id, USD_RATES, table="nope")


def test_many_rows_are_written_in_batches(runtime: Runtime, run_id: UUID) -> None:
    rows = [{"code": f"C{i:04d}"} for i in range(5000)]
    statements: list[str] = []

    def count(conn: object, cursor: object, statement: str, *args: object) -> None:
        if statement.startswith("INSERT INTO data.currencies"):
            statements.append(statement)

    event.listen(runtime.database.engine, "before_cursor_execute", count)
    try:
        result = _insert(runtime, run_id, rows, table="currencies")
    finally:
        event.remove(runtime.database.engine, "before_cursor_execute", count)

    assert result.inserted == 5000
    assert 1 <= len(statements) <= 10


def test_each_insert_writes_one_values_event_with_counts_but_no_values(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)
    _insert(
        runtime,
        run_id,
        [*USD_RATES, {"currency": "EUR", "observation_date": "2026-12-14", "kes_per_unit": 151.2}],
        section=2,
    )

    payloads = [
        row[0]
        for row in postgresql.execute(
            "SELECT payload FROM management.run_events WHERE run_id = %s AND type = 'values' "
            "AND payload->>'table' = 'exchange_rates' ORDER BY seq",
            [run_id],
        ).fetchall()
    ]
    assert payloads[-1] == {
        "table": "exchange_rates",
        "section": 2,
        "section_title": "Interest rates",
        "pages": [3, 4],
        "new": 1,
        "already_stored": 2,
        "revision_candidates": 0,
    }
    assert "151.2" not in json.dumps(payloads)


def test_a_key_given_twice_in_one_call_is_stored_once_and_a_different_value_is_a_revision(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    changed = {**USD_RATES[0], "kes_per_unit": 140}

    result = _insert(runtime, run_id, [USD_RATES[0], USD_RATES[0], changed])

    assert (result.inserted, result.already_stored) == (1, 2)
    assert [r["new"] for r in result.revisions] == ["140.0000"]
    assert len(_rates(postgresql)) == 1


def test_a_value_the_column_rounds_is_not_a_revision_when_inserted_again(
    runtime: Runtime, run_id: UUID
) -> None:
    rows = [{"currency": "USD", "observation_date": "2026-12-14", "kes_per_unit": 129.333333}]
    _insert(runtime, run_id, rows)

    result = _insert(runtime, run_id, rows)

    assert (result.already_stored, result.revisions) == (1, [])


def test_rows_in_one_call_may_leave_out_different_columns(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, [USD_RATES[0], {"currency": "EUR", "observation_date": "2026-12-14"}])

    assert [row[2] for row in _rates(postgresql)] == [None, "129.3300"]


def test_a_number_too_big_for_its_column_is_refused_plainly(runtime: Runtime, run_id: UUID) -> None:
    row = {"currency": "USD", "observation_date": "2026-12-14", "kes_per_unit": 10**9}

    with pytest.raises(RowError, match="PostgreSQL refused the rows"):
        _insert(runtime, run_id, [row])


SAMPLES: dict[str, tuple[dict[str, str], Any, Any]] = {
    "a_real": ({"type": "number", "x-sql-type": "REAL"}, 123456789.123, "nope"),
    "a_double": ({"type": "number", "x-sql-type": "DOUBLE PRECISION"}, 1.5, True),
    "an_integer": ({"type": "integer"}, 7, 7.5),
    "a_boolean": ({"type": "boolean"}, True, "yes"),
    "an_object": ({"type": "object"}, {"a": 1}, []),
    "an_array": ({"type": "array"}, [1, 2], {}),
    "a_moment": (
        {"type": "string", "format": "date-time"},
        "2026-12-18T15:30:00+03:00",
        "2026-12-18T15:30",
    ),
    "a_time": ({"type": "string", "format": "time"}, "15:30:00", "half past"),
    "a_uuid": ({"type": "string", "format": "uuid"}, "6f1ce4a0-3c0f-4c3e-9b53-0d2f3c1c7a11", "x"),
    "a_text": ({"type": "string"}, "hello", 5),
}


@pytest.fixture
def samples(runtime: Runtime, run_id: UUID) -> UUID:
    """A table with a column of every type."""
    columns = {
        name: {"title": name, "description": name, "x-nullable": True, **spec}
        for name, (spec, _, _) in SAMPLES.items()
    }
    key = {"type": "integer", "title": "Key", "description": "Key."}
    columns["key"] = {**key, "x-nullable": False, "x-primary-key": True}
    value = {
        "name": "samples",
        "title": "Samples",
        "description": "One column of each type.",
        "type": "array",
        "items": {"type": "object", "properties": columns},
    }
    apply(
        runtime,
        run_id,
        "create_table",
        {"op": "add", "path": "/properties/samples", "value": value},
    )
    return run_id


def test_every_type_is_stored_and_recognised_when_inserted_again(
    runtime: Runtime, samples: UUID
) -> None:
    row = {"key": 1, **{name: good for name, (_, good, _) in SAMPLES.items()}}

    first = _insert(runtime, samples, [row], table="samples")
    second = _insert(runtime, samples, [row], table="samples")

    assert first.inserted == 1
    assert (second.already_stored, second.revisions) == (1, [])


@pytest.mark.parametrize("name", list(SAMPLES))
def test_a_value_of_the_wrong_type_is_refused_for_every_type(
    runtime: Runtime, samples: UUID, name: str
) -> None:
    with pytest.raises(RowError, match=f"{name} must be"):
        _insert(runtime, samples, [{"key": 1, name: SAMPLES[name][2]}], table="samples")


def test_a_null_object_is_stored_as_sql_null(
    postgresql: Connection, runtime: Runtime, samples: UUID
) -> None:
    _insert(runtime, samples, [{"key": 1, "an_object": None}], table="samples")

    row = postgresql.execute("SELECT an_object IS NULL FROM data.samples").fetchone()
    assert row == (True,)


# --- Reads ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ([("currency", "=", "USD")], 2),
        ([("currency", "!=", "USD")], 0),
        ([("kes_per_unit", ">", 129.4)], 1),
        ([("kes_per_unit", ">=", 129.33)], 2),
        ([("kes_per_unit", "<", 129.4)], 1),
        ([("kes_per_unit", "<=", 129.33)], 1),
        ([("currency", "LIKE", "US")], 2),
        ([("currency", "ILIKE", "us")], 2),
        ([("currency", "LIKE", "%")], 0),
    ],
)
def test_search_rows_filters_one_table(
    runtime: Runtime, run_id: UUID, filters: list[tuple[str, FilterOp, Any]], expected: int
) -> None:
    _insert(runtime, run_id, USD_RATES)

    with unit_of_work(runtime) as work:
        result = search_rows(
            work,
            "exchange_rates",
            [RowFilter(column=c, op=o, value=v) for c, o, v in filters],
            limit=50,
        )

    assert len(result.rows) == expected


def test_search_rows_applies_a_row_limit_and_says_so(runtime: Runtime, run_id: UUID) -> None:
    _insert(runtime, run_id, USD_RATES)

    with unit_of_work(runtime) as work:
        result = search_rows(work, "exchange_rates", [], limit=1)

    assert len(result.rows) == 1
    assert result.truncated is True


def test_search_rows_finds_missing_values_and_refuses_to_order_them(
    runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, [*USD_RATES, {"currency": "EUR", "observation_date": "2026-12-14"}])

    def _count(op: FilterOp) -> int:
        with unit_of_work(runtime) as work:
            found = [RowFilter(column="kes_per_unit", op=op, value=None)]
            return len(search_rows(work, "exchange_rates", found, limit=9).rows)

    assert (_count("="), _count("!=")) == (1, 2)
    with pytest.raises(RowError, match="only = and !="):
        _count("<")


def test_a_filter_compares_with_the_exact_value_given(runtime: Runtime, run_id: UUID) -> None:
    _insert(runtime, run_id, USD_RATES[:1])

    with unit_of_work(runtime) as work:
        above = [RowFilter(column="kes_per_unit", op=">=", value=129.33004)]
        assert search_rows(work, "exchange_rates", above, limit=9).rows == []


def test_query_data_returns_json_ready_values(runtime: Runtime, run_id: UUID) -> None:
    _insert(runtime, run_id, USD_RATES)
    query = (
        "SELECT array_agg(kes_per_unit ORDER BY observation_date) AS rates, "
        "age(max(observation_date), min(observation_date)) AS span FROM exchange_rates"
    )

    with unit_of_work(runtime) as work:
        result = query_data(work, runtime.database.reader, query, limit=5)

    assert json.loads(json.dumps(result.rows)) == [
        {"rates": ["129.3300", "129.4100"], "span": "1 day, 0:00:00"}
    ]


def test_search_rows_refuses_unknown_columns(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="no column colour"), unit_of_work(runtime) as work:
        search_rows(
            work, "exchange_rates", [RowFilter(column="colour", op="=", value="x")], limit=5
        )


def test_query_data_runs_checked_sql(runtime: Runtime, run_id: UUID) -> None:
    _insert(runtime, run_id, USD_RATES)

    with unit_of_work(runtime) as work:
        result = query_data(
            work,
            runtime.database.reader,
            "SELECT currency, count(*) AS n FROM exchange_rates GROUP BY currency",
            limit=10,
        )

    assert result.columns == ["currency", "n"]
    assert result.rows == [{"currency": "USD", "n": 2}]


@pytest.mark.parametrize("huge", ["1e5000", "-1e999999", "1e-999999"])
@pytest.mark.parametrize("sql_type", ["NUMERIC(12,4)", "NUMERIC", "DOUBLE PRECISION"])
def test_a_number_beyond_any_figure_is_refused(
    runtime: Runtime, run_id: UUID, huge: str, sql_type: str
) -> None:
    rate = {"type": "number", "title": "KES", "description": "Rate.", "x-sql-type": sql_type}
    path = "/properties/exchange_rates/items/properties/kes_per_unit"
    if sql_type != "NUMERIC(12,4)":
        apply(runtime, run_id, "change_column", {"op": "replace", "path": path, "value": rate})

    with pytest.raises(RowError, match="kes_per_unit must be a number"):
        _insert(runtime, run_id, [USD_RATES[0] | {"kes_per_unit": huge}])


def test_query_data_fetches_only_the_rows_it_returns(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    """A worker must not hold a whole table in memory because the model asked for it."""
    postgresql.execute(
        "INSERT INTO data.currencies (code, _run_id) "
        "SELECT number || repeat('x', 300), %s FROM generate_series(1, 200000) number",
        [run_id],
    )
    postgresql.commit()
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    with unit_of_work(runtime) as work:
        result = query_data(work, runtime.database.reader, "SELECT * FROM currencies", limit=5)

    assert len(result.rows) == 5
    assert result.truncated is True
    grown = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before
    assert grown < before / 10  # all the rows would take 60 MB and more


def test_a_search_that_takes_too_long_is_an_error_the_model_can_react_to(
    runtime: Runtime, run_id: UUID, connect_as: ConnectAs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("crud.rows.QUERY_TIMEOUT_MS", 50)
    blocker = connect_as("fumbo_agent")
    blocker.autocommit = False
    blocker.execute("LOCK TABLE data.currencies IN ACCESS EXCLUSIVE MODE")

    with pytest.raises(RowError, match="too long"), unit_of_work(runtime) as work:
        search_rows(work, "currencies", [], limit=5)


def test_query_data_runs_as_the_reader_role(
    runtime: Runtime, run_id: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    import crud.rows
    from utils import check_sql

    checked = check_sql("SELECT 1 AS x", set())
    monkeypatch.setattr(
        crud.rows,
        "check_sql",
        lambda *_: type(checked)(sql="SELECT current_user AS who", tables=[]),
    )

    with unit_of_work(runtime) as work:
        result = query_data(work, runtime.database.reader, "SELECT 1", limit=10)

    assert result.rows == [{"who": "fumbo_reader"}]


@pytest.mark.parametrize(
    ("sql", "message"),
    [
        ("SELECT pg_sleep(1)", "statement timeout"),
        ("SELECT lo_create(0)", "read-only transaction"),
    ],
)
def test_query_data_runs_read_only_with_a_statement_timeout(
    runtime: Runtime, run_id: UUID, monkeypatch: pytest.MonkeyPatch, sql: str, message: str
) -> None:
    import crud.rows

    monkeypatch.setattr(crud.rows, "QUERY_TIMEOUT_MS", 50)
    monkeypatch.setattr(crud.rows, "check_sql", lambda *_: CheckedSql(sql=sql, tables=[]))

    with pytest.raises(RowError, match=message), unit_of_work(runtime) as work:
        query_data(work, runtime.database.reader, "SELECT 1", limit=10)


def test_query_data_refuses_sql_that_fails_the_check(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="management"), unit_of_work(runtime) as work:
        query_data(work, runtime.database.reader, "SELECT * FROM management.users", limit=10)


def test_query_data_applies_a_row_limit_and_says_so(runtime: Runtime, run_id: UUID) -> None:
    with unit_of_work(runtime) as work:
        result = query_data(work, runtime.database.reader, "SELECT code FROM currencies", limit=1)

    assert len(result.rows) == 1
    assert result.truncated is True


# --- Updates and deletes -------------------------------------------------------------------


def test_an_update_preview_freezes_the_matching_rows_and_shows_before_and_after(
    runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)

    with unit_of_work(runtime) as work:
        preview = preview_update(
            work,
            run_id,
            "exchange_rates",
            _usd_filter(),
            {"kes_per_unit": 130},
            revision=True,
            section=1,
            sections=SECTIONS,
        )

    assert preview.count == 2
    assert len(preview.target_rows) == 2
    assert all(set(target) == {"row_id", "hash"} for target in preview.target_rows)
    assert preview.sample[0]["before"] == {"kes_per_unit": "129.3300"}
    assert preview.sample[0]["after"] == {"kes_per_unit": "130.0000"}


def test_applying_an_update_changes_only_the_frozen_rows_and_journals_them(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES[:1])
    with unit_of_work(runtime) as work:
        preview = preview_update(
            work,
            run_id,
            "exchange_rates",
            _usd_filter(),
            {"kes_per_unit": 130},
            revision=True,
            section=2,
            sections=SECTIONS,
        )
    _insert(runtime, run_id, USD_RATES[1:])

    with unit_of_work(runtime) as work:
        changed = apply_update(work, run_id, preview)

    assert changed == 1
    assert [row[2] for row in _rates(postgresql)] == ["130.0000", "129.4100"]
    journal = postgresql.execute(
        "SELECT kind, is_revision, source_section, before, after FROM management.row_changes"
    ).fetchall()
    assert journal == [
        ("update", True, 2, {"kes_per_unit": "129.3300"}, {"kes_per_unit": "130.0000"})
    ]


def test_an_update_whose_rows_changed_since_the_preview_writes_nothing(
    postgresql: Connection, runtime: Runtime, run_id: UUID, connect_as: ConnectAs
) -> None:
    _insert(runtime, run_id, USD_RATES)
    with unit_of_work(runtime) as work:
        preview = preview_update(
            work,
            run_id,
            "exchange_rates",
            _usd_filter(),
            {"kes_per_unit": 130},
            revision=False,
            section=1,
            sections=SECTIONS,
        )
    connect_as("fumbo_agent").execute(
        "UPDATE data.exchange_rates SET kes_per_unit = 1 WHERE observation_date = '2026-12-15'"
    )

    with (
        pytest.raises(RowError, match="rows changed since approval"),
        unit_of_work(runtime) as work,
    ):
        apply_update(work, run_id, preview)

    assert [row[2] for row in _rates(postgresql)] == ["129.3300", "1.0000"]


def test_an_update_or_delete_matching_too_many_rows_is_refused(
    runtime: Runtime, run_id: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    import crud.rows

    monkeypatch.setattr(crud.rows, "MAX_TARGET_ROWS", 1)
    _insert(runtime, run_id, USD_RATES)

    with pytest.raises(RowError, match="matches 2 rows"), unit_of_work(runtime) as work:
        preview_delete(work, run_id, "exchange_rates", _usd_filter(), section=1, sections=SECTIONS)


def test_updates_and_deletes_need_a_filter(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="at least one filter"), unit_of_work(runtime) as work:
        preview_delete(work, run_id, "exchange_rates", [], section=1, sections=SECTIONS)


def test_key_columns_cannot_be_updated(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="key"), unit_of_work(runtime) as work:
        preview_update(
            work,
            run_id,
            "exchange_rates",
            _usd_filter(),
            {"currency": "EUR"},
            revision=False,
            section=1,
            sections=SECTIONS,
        )


def test_a_delete_journals_the_full_row_and_removes_only_the_frozen_rows(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES[:1])
    with unit_of_work(runtime) as work:
        preview = preview_delete(
            work, run_id, "exchange_rates", _usd_filter(), section=1, sections=SECTIONS
        )
    _insert(runtime, run_id, USD_RATES[1:])

    with unit_of_work(runtime) as work:
        deleted = apply_delete(work, run_id, preview)

    assert deleted == 1
    assert [row[1] for row in _rates(postgresql)] == ["2026-12-15"]
    before = postgresql.execute("SELECT kind, before FROM management.row_changes").fetchone()
    assert before is not None
    assert before[0] == "delete"
    assert {"_row_id", "_run_id", "_source_section", "_inserted_at", "currency"} <= set(before[1])


def test_an_update_needs_a_column_to_change(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="at least one column"), unit_of_work(runtime) as work:
        preview_update(
            work,
            run_id,
            "exchange_rates",
            _usd_filter(),
            {},
            revision=False,
            section=1,
            sections=SECTIONS,
        )


def test_previews_and_applied_deletes_write_values_events(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)
    with unit_of_work(runtime) as work:
        preview = preview_delete(
            work, run_id, "exchange_rates", _usd_filter(), section=1, sections=SECTIONS
        )
    with unit_of_work(runtime) as work:
        apply_delete(work, run_id, preview)

    payloads = [
        row[0]
        for row in postgresql.execute(
            "SELECT payload FROM management.run_events WHERE type = 'values' "
            "ORDER BY seq DESC LIMIT 2"
        ).fetchall()
    ]
    assert payloads[0]["deleted"] == 2
    assert payloads[1]["waiting_for_approval"] == 2


def test_previews_and_applied_updates_write_values_events(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)
    with unit_of_work(runtime) as work:
        preview = preview_update(
            work,
            run_id,
            "exchange_rates",
            _usd_filter(),
            {"kes_per_unit": 130},
            revision=True,
            section=1,
            sections=SECTIONS,
        )
    with unit_of_work(runtime) as work:
        apply_update(work, run_id, preview)

    payloads = [
        row[0]
        for row in postgresql.execute(
            "SELECT payload FROM management.run_events WHERE type = 'values' "
            "ORDER BY seq DESC LIMIT 2"
        ).fetchall()
    ]
    assert payloads[0]["revised"] == 2
    assert payloads[1]["waiting_for_approval"] == 2


# --- Provenance ----------------------------------------------------------------------------


def test_a_values_run_is_the_inserting_run_until_a_later_update_changes_it(
    postgresql: Connection, runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES[:1], section=1)
    row_id = postgresql.execute("SELECT _row_id FROM data.exchange_rates").fetchone()[0]  # type: ignore[index]
    later = insert_run(postgresql, insert_task(postgresql), status="running")

    with unit_of_work(runtime) as work:
        assert value_provenance(work, "exchange_rates", row_id, "kes_per_unit") == (run_id, 1)
        preview = preview_update(
            work,
            later,
            "exchange_rates",
            _usd_filter(),
            {"kes_per_unit": 130},
            revision=True,
            section=2,
            sections=SECTIONS,
        )
    with unit_of_work(runtime) as work:
        apply_update(work, later, preview)

    with unit_of_work(runtime) as work:
        assert value_provenance(work, "exchange_rates", row_id, "kes_per_unit") == (later, 2)
        assert value_provenance(work, "exchange_rates", row_id, "currency") == (run_id, 1)


def test_a_row_that_is_not_stored_has_no_provenance(runtime: Runtime, run_id: UUID) -> None:
    with pytest.raises(RowError, match="no row 999"), unit_of_work(runtime) as work:
        value_provenance(work, "exchange_rates", 999, "currency")


def test_deleting_a_row_others_refer_to_is_refused_plainly(runtime: Runtime, run_id: UUID) -> None:
    _insert(runtime, run_id, USD_RATES)
    usd = [RowFilter(column="code", op="=", value="USD")]
    with unit_of_work(runtime) as work:
        preview = preview_delete(work, run_id, "currencies", usd, section=1, sections=SECTIONS)

    with pytest.raises(RowError, match="still referenced"), unit_of_work(runtime) as work:
        apply_delete(work, run_id, preview)


def test_an_update_too_big_for_its_column_is_refused_plainly(
    runtime: Runtime, run_id: UUID
) -> None:
    _insert(runtime, run_id, USD_RATES)
    with unit_of_work(runtime) as work:
        preview = preview_update(
            work,
            run_id,
            "exchange_rates",
            _usd_filter(),
            {"kes_per_unit": 10**9},
            revision=False,
            section=1,
            sections=SECTIONS,
        )

    with pytest.raises(RowError, match="PostgreSQL refused"), unit_of_work(runtime) as work:
        apply_update(work, run_id, preview)
