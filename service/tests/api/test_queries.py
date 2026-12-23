"""Asking for figures the way charts do (spec 13, architecture §6.4)."""

import math
from typing import Any

import httpx
import pytest

from schema import widgets
from seed import World
from tests.conftest import Connection
from tests.factories import value_of
from utils import reader

AN_ID = "0198c5a0-0000-7000-8000-000000000001"


class Asking:
    """Asks for figures of one seeded table, with columns by stored name."""

    def __init__(self, browser: httpx.AsyncClient, world: World, table: str) -> None:
        self.browser, self.table = browser, world.tables[table]

    def column(self, name: str, **more: Any) -> dict[str, Any]:
        return {"column_id": str(self.table.columns[name]), **more}

    async def post(self, select: list[Any], **more: Any) -> httpx.Response:
        query = {"table_id": str(self.table.id), "select": select} | more
        return await self.browser.post("/api/data/query", json=query)

    async def rows(self, select: list[Any], **more: Any) -> list[list[Any]]:
        response = await self.post(select, **more)
        assert response.status_code == 200, response.json()
        rows: list[list[Any]] = response.json()["rows"]
        return rows


@pytest.fixture
def rates(without_access: httpx.AsyncClient, world: World) -> Asking:
    return Asking(without_access, world, "exchange_rates")


@pytest.fixture
def bills(without_access: httpx.AsyncClient, world: World) -> Asking:
    return Asking(without_access, world, "treasury_bill_auctions")


async def test_figures_are_grouped_by_what_is_not_aggregated(
    rates: Asking, postgresql: Connection
) -> None:
    rows = await rates.rows(
        [
            rates.column("currency"),
            rates.column("kes_per_unit", agg="avg"),
            rates.column("kes_per_unit", agg="min"),
            rates.column("kes_per_unit", agg="max"),
            {"agg": "count"},
        ]
    )

    assert [row[0] for row in rows] == ["EUR", "GBP", "TZS", "UGX", "USD"]
    average = value_of(
        postgresql, "SELECT avg(kes_per_unit) FROM data.exchange_rates WHERE currency = 'EUR'"
    )
    assert math.isclose(rows[0][1], average)
    assert rows[0][2] < rows[0][1] < rows[0][3]
    assert rows[0][4] == 59


async def test_columns_come_with_their_titles_and_how_they_are_written(rates: Asking) -> None:
    response = await rates.post(
        [
            rates.column("observation_date", bucket="month"),
            rates.column("kes_per_unit", agg="sum"),
            {"agg": "count"},
        ]
    )

    assert response.json()["columns"] == [
        {"title": "Date", "type": "string", "format": "date", "decimals": None},
        {"title": "Total KES per unit", "type": "number", "format": None, "decimals": 4},
        {"title": "Number of rows", "type": "integer", "format": None, "decimals": None},
    ]


@pytest.mark.parametrize(
    ("bucket", "first"),
    [
        ("day", "2026-09-28"),
        ("week", "2026-09-28"),
        ("month", "2026-09-01"),
        ("quarter", "2026-07-01"),
        ("year", "2026-01-01"),
    ],
)
async def test_dates_are_put_in_buckets(rates: Asking, bucket: str, first: str) -> None:
    rows = await rates.rows(
        [rates.column("observation_date", bucket=bucket), {"agg": "count"}], limit=500
    )

    assert rows[0][0] == first
    assert sum(row[1] for row in rows) == rates.table.rows


@pytest.mark.parametrize(
    ("column", "op", "value", "condition"),
    [
        ("tenor_days", "=", 91, "tenor_days = 91"),
        ("tenor_days", "!=", 91, "tenor_days <> 91"),
        ("tenor_days", "in", [91, 182], "tenor_days IN (91, 182)"),
        ("average_rate", ">", 8.2, "average_rate > 8.2"),
        ("average_rate", "<=", "8.2", "average_rate <= 8.2"),
        ("auction_date", ">=", "2026-01-01", "auction_date >= '2026-01-01'"),
        ("auction_date", "<", "2026-01-01", "auction_date < '2026-01-01'"),
        ("average_rate", "is_empty", None, "average_rate IS NULL"),
        ("average_rate", "is_not_empty", None, "average_rate IS NOT NULL"),
    ],
)
async def test_rows_are_filtered(
    bills: Asking, postgresql: Connection, column: str, op: str, value: Any, condition: str
) -> None:
    condition_ = bills.column(column, op=op) | ({} if value is None else {"value": value})

    [[count]] = await bills.rows([{"agg": "count"}], filters=[condition_])

    assert count == value_of(
        postgresql, f"SELECT count(*) FROM data.treasury_bill_auctions WHERE {condition}"
    )


async def test_text_is_searched_as_it_is_written(
    without_access: httpx.AsyncClient, world: World
) -> None:
    currencies = Asking(without_access, world, "currencies")

    async def _named(value: str) -> list[list[Any]]:
        contains = currencies.column("name", op="contains", value=value)
        return await currencies.rows([currencies.column("code")], filters=[contains])

    assert await _named("SHILLING") == [["TZS"], ["UGX"]]
    assert await _named("%") == []
    assert await _named("'; DROP TABLE data.currencies --") == []


async def test_the_order_and_limit_are_as_asked(bills: Asking) -> None:
    select = [bills.column("auction_date"), bills.column("tenor_days")]
    response = await bills.post(
        select, order_by=[{"position": 0, "descending": True}, {"position": 1}], limit=2
    )

    found = response.json()
    assert found["rows"] == [["2026-12-17", 91], ["2026-12-17", 182]]
    assert found["is_cut_short"] is True


@pytest.mark.parametrize(
    ("select", "more"),
    [
        ([{"column_id": AN_ID}], {}),
        ([("currency", {"agg": "sum"})], {}),
        ([("currency", {"agg": "avg"})], {}),
        ([("currency", {"bucket": "week"})], {}),
        ([("kes_per_unit", {"bucket": "week"})], {}),
        ([{"agg": "count"}], {"filters": [("kes_per_unit", {"op": "=", "value": "a lot"})]}),
        ([{"agg": "count"}], {"filters": [("kes_per_unit", {"op": "=", "value": "NaN"})]}),
        ([{"agg": "count"}], {"filters": [("kes_per_unit", {"op": "=", "value": True})]}),
        ([{"agg": "count"}], {"filters": [("kes_per_unit", {"op": "contains", "value": "1"})]}),
        ([{"agg": "count"}], {"filters": [("kes_per_unit", {"op": "="})]}),
        ([{"agg": "count"}], {"filters": [("kes_per_unit", {"op": "in", "value": 1})]}),
        ([{"agg": "count"}], {"filters": [("currency", {"op": "=", "value": 1})]}),
        ([{"agg": "count"}], {"filters": [("currency", {"op": "=", "value": "a\u0000"})]}),
        (
            [{"agg": "count"}],
            {"filters": [("observation_date", {"op": "=", "value": "yesterday"})]},
        ),
        ([{"agg": "count"}], {"filters": [{"column_id": AN_ID, "op": "=", "value": 1}]}),
        ([{"agg": "count"}], {"limit": widgets.MAX_POINTS + 1}),
    ],
)
async def test_what_does_not_fit_the_table_is_refused(
    rates: Asking, select: list[Any], more: dict[str, Any]
) -> None:
    def _named(given: Any) -> Any:
        return rates.column(given[0], **given[1]) if isinstance(given, tuple) else given

    if "filters" in more:
        more = more | {"filters": [_named(condition) for condition in more["filters"]]}

    response = await rates.post([_named(selected) for selected in select], **more)

    assert response.status_code == 422, response.json()


async def test_figures_of_a_hidden_or_unknown_table_are_not_found(
    without_access: httpx.AsyncClient, world: World
) -> None:
    hidden = Asking(without_access, world, "domestic_debt")

    refused = await hidden.post([{"agg": "count"}])
    unknown = await hidden.post([{"agg": "count"}], table_id=AN_ID)

    assert (refused.status_code, refused.json()) == (404, unknown.json())


async def test_a_query_that_takes_too_long_is_stopped(
    rates: Asking, postgresql: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reader, "STATEMENT_TIMEOUT_MS", 50)
    postgresql.execute("LOCK TABLE data.exchange_rates")

    response = await rates.post([{"agg": "count"}])

    assert (response.status_code, response.json()["code"]) == (422, "too_slow")
    postgresql.rollback()


async def test_a_total_too_big_to_calculate_is_told_plainly(
    admin: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    postgresql.execute("ALTER TABLE data.exchange_rates ALTER kes_per_unit TYPE double precision")
    postgresql.execute("UPDATE data.exchange_rates SET kes_per_unit = 1.7e308")
    postgresql.commit()
    asking = Asking(admin, world, "exchange_rates")

    response = await asking.post([asking.column("kes_per_unit", agg="sum")])

    assert (response.status_code, response.json()["code"]) == (422, "wrong_values")
