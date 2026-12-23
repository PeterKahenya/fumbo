"""Kinds of columns the seed world doesn't have, and time ranges (architecture §6.4)."""

from datetime import date
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine

from errors import ApiError
from models import DataColumn, DataTable
from schema.widgets import Query
from tests.conftest import Connection
from utils.query_builder import build_query

TABLE = DataTable(id=uuid4(), name="readings", title="Readings")


def _column(name: str, json_type: str, format: str | None = None) -> DataColumn:
    return DataColumn(
        id=uuid4(),
        name=name,
        title=name.capitalize(),
        description="",
        json_type=json_type,
        format=format,
        sql_type="",
        nullable=True,
        is_primary_key=False,
    )


COLUMNS = {
    c.name: c
    for c in (
        _column("station", "string"),
        _column("taken_at", "string", "date-time"),
        _column("time_of_day", "string", "time"),
        _column("device", "string", "uuid"),
        _column("is_valid", "boolean"),
        _column("details", "object"),
    )
}
DEVICE = "0198c5a0-0000-7000-8000-000000000001"


@pytest.fixture
def readings(postgresql: Connection) -> Connection:
    postgresql.execute(
        "CREATE TABLE data.readings (station text, taken_at timestamptz, time_of_day time,"
        " device uuid, is_valid boolean, details jsonb)"
    )
    # 21:30 UTC on the 1st is half past midnight on the 2nd in Nairobi.
    postgresql.execute(
        "INSERT INTO data.readings VALUES"
        f" ('A', '2026-12-01T21:30:00Z', '21:30', '{DEVICE}', true, '{{}}'),"
        " ('B', '2026-12-01T12:00:00Z', '12:00', NULL, false, NULL)"
    )
    return postgresql


def _query(select: list[Any], filters: list[Any] | None = None) -> Query:
    def _by_id(given: Any) -> dict[str, Any]:
        name, more = given if isinstance(given, tuple) else (given, {})
        return {"column_id": COLUMNS[name].id, **more}

    return Query.model_validate(
        {
            "table_id": TABLE.id,
            "select": [_by_id(selected) for selected in select],
            "filters": [_by_id(condition) for condition in filters or []],
        }
    )


def _rows(connection: Connection, query: Query, since: date | None = None) -> list[Any]:
    built = build_query(TABLE, list(COLUMNS.values()), query, since=since)
    compiled = built.statement.compile(
        dialect=create_engine("postgresql+psycopg://").dialect,
        compile_kwargs={"render_postcompile": True},
    )
    return connection.execute(str(compiled), compiled.params).fetchall()


def test_times_are_grouped_by_the_day_it_was_in_nairobi(readings: Connection) -> None:
    rows = _rows(readings, _query([("taken_at", {"bucket": "day"}), "station"]))

    assert rows == [(date(2026, 12, 1), "B"), (date(2026, 12, 2), "A")]


@pytest.mark.parametrize(
    ("column", "op", "value"),
    [
        ("taken_at", ">", "2026-12-02T00:00:00"),
        ("taken_at", "=", "2026-12-01T21:30:00Z"),
        ("time_of_day", ">", "20:00"),
        ("device", "=", DEVICE),
        ("is_valid", "=", True),
        ("is_valid", "!=", False),
    ],
)
def test_every_kind_of_value_can_be_compared(
    readings: Connection, column: str, op: str, value: Any
) -> None:
    query = _query(["station"], [(column, {"op": op, "value": value})])

    assert _rows(readings, query) == [("A",)]


@pytest.mark.parametrize(
    ("select", "filters"),
    [
        (["station"], [("details", {"op": "=", "value": "{}"})]),
        (["station"], [("is_valid", {"op": "=", "value": "yes"})]),
        (["station"], [("device", {"op": "=", "value": 5})]),
        ([("is_valid", {"agg": "max"})], []),
        ([("details", {"agg": "min"})], []),
    ],
)
def test_what_cannot_be_compared_is_refused(select: list[Any], filters: list[Any]) -> None:
    with pytest.raises(ApiError) as refused:
        build_query(TABLE, list(COLUMNS.values()), _query(select, filters))
    assert refused.value.status == 422


def test_a_time_range_keeps_what_is_recent(readings: Connection) -> None:
    assert _rows(readings, _query(["station"]), date(2026, 12, 2)) == [("A",)]


def test_a_time_range_leaves_a_table_without_dates_whole(readings: Connection) -> None:
    without_dates = [c for c in COLUMNS.values() if c.name != "taken_at"]

    built = build_query(TABLE, without_dates, _query(["station"]), since=date(2030, 1, 1))

    assert "WHERE true" in str(built.statement) or "WHERE" not in str(built.statement)


def test_a_column_that_is_gone_is_named_as_gone() -> None:
    query = Query.model_validate({"table_id": TABLE.id, "select": [{"column_id": UUID(int=1)}]})

    with pytest.raises(ApiError) as refused:
        build_query(TABLE, list(COLUMNS.values()), query)
    assert (refused.value.status, refused.value.code) == (422, "column_gone")
