"""Each user's view of a table, starting from what Fumbo suggests (spec 13, plan F19)."""

import asyncio
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from redis.exceptions import ConnectionError as RedisConnectionError

from assistant import layout
from seed import World
from tests.conftest import Connection
from tests.doubles import ListeningModel, turn
from tests.factories import value_of


def _suggests(*widgets: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    return ("StartingLayout", {"widgets": list(widgets)})


RATES_LINE = {
    "title": "Rates by week",
    "kind": "line",
    "table": "exchange_rates",
    "select": [
        {"column": "observation_date", "bucket": "week"},
        {"column": "kes_per_unit", "agg": "avg"},
        {"column": "currency"},
    ],
    "order_by": [{"position": 0}],
    "x": 0,
    "y": [1],
    "series": 2,
}
DEBT_BARS = {
    "title": "Debt by holder",
    "kind": "bar",
    "table": "domestic_debt",
    "select": [{"column": "holder"}, {"column": "amount_outstanding", "agg": "sum"}],
    "x": 0,
    "y": [1],
}


async def _view(browser: httpx.AsyncClient, world: World, table: str) -> dict[str, Any]:
    response = await browser.get(f"/api/catalogue/{world.tables[table].id}/view")
    assert response.status_code == 200, response.json()
    view: dict[str, Any] = response.json()
    return view


def _titles(view: dict[str, Any]) -> list[str]:
    return [widget["title"] for widget in view["widgets"]]


async def test_a_table_opens_with_the_views_the_model_picks(
    without_access: httpx.AsyncClient, world: World, assistant: ListeningModel
) -> None:
    assistant.says(turn("", _suggests(RATES_LINE)))

    view = await _view(without_access, world, "exchange_rates")

    assert view["title"] == "Exchange rates"
    assert (view["scope"], view["table_id"]) == (
        "personal",
        str(world.tables["exchange_rates"].id),
    )
    [line, rows] = view["widgets"]
    columns = world.tables["exchange_rates"].columns
    assert line["title"] == "Rates by week"
    assert line["origin"] == "ai_layout"
    assert line["spec"]["query"]["select"][1]["column_id"] == str(columns["kes_per_unit"])
    assert line["layout"] == {"x": 0, "y": 0, "w": 6, "h": 5}
    assert rows["kind"] == "raw_rows"
    assert rows["layout"] == {"x": 0, "y": 5, "w": 12, "h": 8}


async def test_opening_it_again_returns_the_saved_view(
    without_access: httpx.AsyncClient, world: World, assistant: ListeningModel
) -> None:
    assistant.says(turn("", _suggests(RATES_LINE)))

    first = await _view(without_access, world, "exchange_rates")
    second = await _view(without_access, world, "exchange_rates")

    assert first == second
    assert len(assistant.heard) == 1


async def test_a_suggestion_is_shared_until_the_table_changes(
    admin: httpx.AsyncClient,
    with_access: httpx.AsyncClient,
    without_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
    postgresql: Connection,
) -> None:
    assistant.says(turn("", _suggests(RATES_LINE)))
    await _view(without_access, world, "exchange_rates")

    await _view(with_access, world, "exchange_rates")
    assert len(assistant.heard) == 1

    postgresql.execute("UPDATE management.schema_changes SET applied_at = now()")
    postgresql.commit()
    await _view(admin, world, "exchange_rates")
    assert len(assistant.heard) == 2


async def test_views_of_related_tables_are_only_for_those_who_can_see_them(
    with_access: httpx.AsyncClient,
    without_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
) -> None:
    mentions = RATES_LINE | {"title": "Rates beside Domestic debt"}
    assistant.says(turn("", _suggests(RATES_LINE, DEBT_BARS, mentions)))

    assert _titles(await _view(with_access, world, "currencies")) == [
        "Rates by week",
        "Debt by holder",
        "Rates beside Domestic debt",
        "Currencies",
    ]
    assert _titles(await _view(without_access, world, "currencies")) == [
        "Rates by week",
        "Currencies",
    ]


async def test_the_model_sees_rows_of_the_table_itself_only(
    without_access: httpx.AsyncClient, world: World, assistant: ListeningModel
) -> None:
    await _view(without_access, world, "currencies")

    told = assistant.everything_heard()
    assert "Ugandan shilling" in told  # a row of its own
    assert "amount_outstanding" in told  # what a related table is like
    assert "Commercial banks" not in told  # but none of its rows
    assert "36" in told or "144" in told  # and how many it has


@pytest.mark.parametrize(
    "wrong",
    [
        {**RATES_LINE, "table": "secrets"},
        {**RATES_LINE, "select": [{"column": "password"}, {"column": "kes_per_unit"}]},
        {**RATES_LINE, "y": [7]},
        {**RATES_LINE, "select": [{"column": "currency", "agg": "sum"}] * 3},
        {**RATES_LINE, "title": " "},
        {**RATES_LINE, "kind": "stat"},
        {**RATES_LINE, "y": [2], "series": None},
    ],
)
async def test_a_view_that_cannot_be_drawn_is_left_out(
    without_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
    wrong: dict[str, Any],
) -> None:
    good = {**RATES_LINE, "title": "Good"}
    assistant.says(turn("", _suggests(wrong, good)))

    view = await _view(without_access, world, "exchange_rates")

    assert _titles(view) == ["Good", "Exchange rates"]


async def _kinds(browser: httpx.AsyncClient, world: World, table: str) -> list[tuple[str, str]]:
    view = await _view(browser, world, table)
    return [(w["spec"].get("chart", w["kind"]), w["title"]) for w in view["widgets"]]


@pytest.mark.parametrize("answer", ["nothing", "words", "nothing usable", "an error", "too late"])
async def test_without_a_usable_answer_rules_pick_the_views(
    without_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
    monkeypatch: pytest.MonkeyPatch,
    answer: str,
) -> None:
    if answer == "words":
        assistant.says(turn("I'd rather not."))
    elif answer == "nothing usable":
        assistant.says(turn("", _suggests({**RATES_LINE, "table": "secrets"})))
    elif answer == "an error":
        assistant.is_down = True
    elif answer == "too late":
        monkeypatch.setattr(layout, "LAYOUT_TIMEOUT_SECONDS", 0.05)
        assistant.delay_seconds = 0.3
        assistant.says(turn("", _suggests(RATES_LINE)))
    else:
        assistant.says(turn("", ("StartingLayout", {"widgets": []})))

    kinds = await _kinds(without_access, world, "exchange_rates")

    assert kinds == [
        ("stat", "KES per unit: EUR"),
        ("stat", "KES per unit: GBP"),
        ("stat", "KES per unit: TZS"),
        ("stat", "KES per unit: UGX"),
        ("line", "KES per unit over time"),
        ("bar", "KES per unit by currency"),
        ("raw_rows", "Exchange rates"),
    ]


async def test_rules_suit_the_columns_a_table_has(
    without_access: httpx.AsyncClient, world: World, assistant: ListeningModel
) -> None:
    assistant.is_down = True

    assert await _kinds(without_access, world, "treasury_bill_auctions") == [
        ("stat", "Average rate: 91"),
        ("stat", "Average rate: 182"),
        ("stat", "Average rate: 364"),
        ("line", "Average rate over time"),
        ("bar", "Average rate by tenor in days"),
        ("scatter", "Average rate and amount accepted"),
        ("raw_rows", "Treasury bill auctions"),
    ]
    assert await _kinds(without_access, world, "currencies") == [
        ("stat", "Number of rows"),
        ("raw_rows", "Currencies"),
    ]


async def test_every_view_the_rules_pick_has_data(
    without_access: httpx.AsyncClient, world: World, assistant: ListeningModel
) -> None:
    assistant.is_down = True

    for table in ("exchange_rates", "treasury_bill_auctions", "currencies"):
        for widget in (await _view(without_access, world, table))["widgets"][:-1]:
            query = widget["spec"]["query"]
            found = await without_access.post("/api/data/query", json=query)
            assert found.status_code == 200, found.json()
            assert found.json()["rows"]
            assert not found.json()["is_cut_short"] or widget["kind"] == "stat"


async def test_two_viewers_at_once_pay_for_one_answer(
    with_access: httpx.AsyncClient,
    without_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
) -> None:
    assistant.says(turn("", _suggests(RATES_LINE)))
    assistant.delay_seconds = 0.2

    views = await asyncio.gather(
        *(
            _view(browser, world, "exchange_rates")
            for browser in (with_access, without_access, without_access)
        )
    )

    assert len(assistant.heard) == 1
    assert views[1] == views[2]
    assert views[0]["id"] != views[1]["id"]


async def test_no_database_connection_waits_for_the_model(
    without_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
    postgresql: Connection,
) -> None:
    assistant.says(turn("", _suggests(RATES_LINE)))
    assistant.delay_seconds = 0.5

    opening = asyncio.create_task(_view(without_access, world, "exchange_rates"))
    while not assistant.heard:
        await asyncio.sleep(0.01)
    waiting = value_of(
        postgresql,
        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
        " AND usename = 'fumbo_service' AND state LIKE 'idle in transaction%%'",
    )
    await opening

    assert waiting == 0


async def test_a_hidden_table_has_no_view(
    without_access: httpx.AsyncClient, world: World, assistant: ListeningModel
) -> None:
    hidden = await without_access.get(f"/api/catalogue/{world.tables['domestic_debt'].id}/view")

    assert hidden.status_code == 404
    assert assistant.heard == []


async def test_a_table_opens_without_redis_too(
    app: FastAPI,
    without_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _down(*_: Any, **__: Any) -> None:
        raise RedisConnectionError

    monkeypatch.setattr(app.state.runtime.redis, "lock", _down)

    view = await _view(without_access, world, "currencies")

    assert _titles(view) == ["Number of rows", "Currencies"]
    assert assistant.heard == []


async def test_a_kept_view_of_a_column_that_is_gone_is_left_out(
    without_access: httpx.AsyncClient,
    with_access: httpx.AsyncClient,
    world: World,
    assistant: ListeningModel,
    postgresql: Connection,
) -> None:
    assistant.says(turn("", _suggests(RATES_LINE)))
    await _view(with_access, world, "currencies")
    # The related table changed, which doesn't make the suggestion for this one old.
    postgresql.execute(
        "UPDATE management.data_columns SET removed_at = now() WHERE id = %s",
        [world.tables["exchange_rates"].columns["kes_per_unit"]],
    )
    postgresql.commit()

    assert _titles(await _view(without_access, world, "currencies")) == ["Currencies"]


async def test_opening_or_sharing_a_table_does_not_count_as_changing_it(
    admin: httpx.AsyncClient, world: World, assistant: ListeningModel
) -> None:
    path = f"/api/catalogue/{world.tables['currencies'].id}"
    before = (await admin.get(path)).json()["last_changed_at"]
    assistant.says(turn("", _suggests(RATES_LINE)))

    await _view(admin, world, "currencies")
    await admin.patch(path, json={"visibility": "granted"})

    assert (await admin.get(path)).json()["last_changed_at"] == before
