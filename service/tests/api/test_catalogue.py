"""Finding tables and reading what they hold (spec 13)."""

import httpx
import pytest

from crud import catalogue
from seed import World
from tests.conftest import Connection
from tests.factories import insert_operation, insert_run, insert_task

AN_ID = "0198c5a0-0000-7000-8000-000000000001"


async def _found(browser: httpx.AsyncClient, **params: str) -> list[str]:
    response = await browser.get("/api/catalogue", params=params)
    assert response.status_code == 200
    return [table["title"] for table in response.json()["tables"]]


@pytest.mark.parametrize(
    ("q", "titles"),
    [
        ("exchange", ["Exchange rates"]),
        ("trading days", ["Exchange rates"]),
        ("Tenor", ["Treasury bill auctions"]),
        ("exch", ["Exchange rates"]),
        ("%", []),
        ("nothing like it", []),
        ("  ", ["Currencies", "Domestic debt", "Exchange rates", "Treasury bill auctions"]),
    ],
)
@pytest.mark.usefixtures("world")
async def test_tables_are_found_by_title_description_and_column(
    admin: httpx.AsyncClient, q: str, titles: list[str]
) -> None:
    assert await _found(admin, q=q) == titles


async def test_the_best_match_comes_first(admin: httpx.AsyncClient, world: World) -> None:
    # Exchange rates and Domestic debt mention currencies too.
    assert (await _found(admin, q="currency"))[0] == "Currencies"


async def test_a_table_says_how_much_it_holds_and_what_fills_it(
    admin: httpx.AsyncClient, world: World
) -> None:
    listed = (await admin.get("/api/catalogue", params={"q": "exchange"})).json()["tables"]

    [table] = listed
    seeded = world.tables["exchange_rates"]
    assert (table["id"], table["column_count"], table["row_count"]) == (
        str(seeded.id),
        3,
        seeded.rows,
    )
    assert table["row_count_is_estimate"] is False
    task_id = str(world.tasks["CBK weekly bulletin"])
    assert table["filled_by"] == [{"id": task_id, "name": "CBK weekly bulletin"}]
    assert table["last_changed_at"].startswith("2026-12-18T12:31")


async def test_tables_are_filtered_by_the_task_that_fills_them(
    admin: httpx.AsyncClient, world: World
) -> None:
    release, bulletin = (world.tasks[n] for n in ("KNBS CPI release", "CBK weekly bulletin"))

    assert await _found(admin, task_id=str(release)) == []
    assert len(await _found(admin, task_id=str(bulletin))) == 4


async def test_runs_that_stored_nothing_or_were_undone_do_not_fill_a_table(
    admin: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    table_id = str(world.tables["exchange_rates"].id)
    for status, inserted in (("completed", 0), ("rolled_back", 5)):
        run_id = insert_run(postgresql, insert_task(postgresql), status=status)
        insert_operation(
            postgresql,
            run_id,
            1,
            kind="insert_rows",
            status="applied",
            applied_at="2026-12-20T00:00:00Z",
            result={"table_id": table_id, "inserted": inserted, "already_stored": 5},
        )

    [table] = (await admin.get("/api/catalogue", params={"q": "exchange"})).json()["tables"]

    assert [task["name"] for task in table["filled_by"]] == ["CBK weekly bulletin"]
    assert table["last_changed_at"].startswith("2026-12-18")


async def test_a_big_table_is_estimated_not_counted(
    admin: httpx.AsyncClient,
    world: World,
    postgresql: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    postgresql.execute("ANALYZE data.exchange_rates")
    postgresql.commit()
    monkeypatch.setattr(catalogue, "COUNT_EXACTLY_UP_TO", 200)

    [table] = (await admin.get("/api/catalogue", params={"q": "exchange"})).json()["tables"]

    assert table["row_count_is_estimate"] is True
    assert table["row_count"] == world.tables["exchange_rates"].rows


async def test_only_admins_are_told_who_can_see_a_table(
    admin: httpx.AsyncClient, with_access: httpx.AsyncClient, world: World
) -> None:
    path = f"/api/catalogue/{world.tables['domestic_debt'].id}"

    assert (await admin.get(path)).json()["visibility"] == "granted"
    assert (await with_access.get(path)).json()["visibility"] is None


async def test_a_table_describes_its_columns_in_words(
    without_access: httpx.AsyncClient, world: World
) -> None:
    seeded = world.tables["exchange_rates"]

    table = (await without_access.get(f"/api/catalogue/{seeded.id}")).json()

    assert table["description"] == (
        "Daily mean exchange rates, one row per currency and trading day."
    )
    assert table["columns"] == [
        {
            "id": str(seeded.columns["currency"]),
            "title": "Currency",
            "description": "ISO 4217 code.",
            "type": "string",
            "format": None,
            "decimals": None,
            "is_key": True,
            "is_required": True,
            "refers_to": {"id": str(world.tables["currencies"].id), "title": "Currencies"},
        },
        {
            "id": str(seeded.columns["observation_date"]),
            "title": "Date",
            "description": "Trading day.",
            "type": "string",
            "format": "date",
            "decimals": None,
            "is_key": True,
            "is_required": True,
            "refers_to": None,
        },
        {
            "id": str(seeded.columns["kes_per_unit"]),
            "title": "KES per unit",
            "description": "Mean rate in Kenyan shillings.",
            "type": "number",
            "format": None,
            "decimals": 4,
            "is_key": False,
            "is_required": False,
            "refers_to": None,
        },
    ]


async def test_related_tables_are_shown_in_both_directions_if_allowed(
    with_access: httpx.AsyncClient, without_access: httpx.AsyncClient, world: World
) -> None:
    currencies = f"/api/catalogue/{world.tables['currencies'].id}"
    rates = f"/api/catalogue/{world.tables['exchange_rates'].id}"

    async def _related(browser: httpx.AsyncClient, path: str) -> list[tuple[str, str]]:
        related = (await browser.get(path)).json()["related"]
        return [(table["title"], table["direction"]) for table in related]

    assert await _related(with_access, currencies) == [
        ("Domestic debt", "referred_by"),
        ("Exchange rates", "referred_by"),
    ]
    assert await _related(without_access, currencies) == [("Exchange rates", "referred_by")]
    assert await _related(without_access, rates) == [("Currencies", "refers_to")]


async def test_a_column_does_not_say_that_it_refers_to_a_hidden_table(
    admin: httpx.AsyncClient, without_access: httpx.AsyncClient, world: World
) -> None:
    await admin.patch(
        f"/api/catalogue/{world.tables['currencies'].id}", json={"visibility": "granted"}
    )

    table = (await without_access.get(f"/api/catalogue/{world.tables['exchange_rates'].id}")).json()

    assert (table["columns"][0]["refers_to"], table["related"]) == (None, [])


async def test_a_table_someone_may_not_see_looks_like_one_that_does_not_exist(
    without_access: httpx.AsyncClient, world: World
) -> None:
    hidden = world.tables["domestic_debt"]
    column = next(iter(hidden.columns.values()))
    for path in (
        "/api/catalogue/{}",
        "/api/data/{}/rows",
        "/api/data/{}/rows/1/provenance?column_id=" + str(column),
    ):
        refused = await without_access.get(path.format(hidden.id))
        unknown = await without_access.get(path.format(AN_ID))

        assert refused.status_code == 404
        assert refused.json() == unknown.json()


# --- History -------------------------------------------------------------------------------


async def test_a_tables_history_says_what_each_run_did_to_it(
    admin: httpx.AsyncClient, world: World
) -> None:
    table = world.tables["exchange_rates"]

    history = (await admin.get(f"/api/catalogue/{table.id}/history")).json()

    second, first = history["runs"]
    assert (first["run"]["number"], first["changes"]) == (
        146,
        [{"kind": "create_table", "column_title": None}],
    )
    assert (second["run"]["number"], second["changes"]) == (147, [])
    assert first["inserted"] + second["inserted"] == table.rows
    assert (second["updated"], second["deleted"], second["is_undone"]) == (1, 0, False)
    assert {column["run"]["number"] for column in history["columns"]} == {146}
    assert {column["column_id"] for column in history["columns"]} == {
        str(id) for id in table.columns.values()
    }


async def test_a_run_that_was_rolled_back_stays_in_the_history(
    admin: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    postgresql.execute(
        "UPDATE management.runs SET status = 'rolled_back' WHERE id = %s", [world.runs[147]]
    )
    postgresql.commit()

    path = f"/api/catalogue/{world.tables['exchange_rates'].id}/history"
    history = (await admin.get(path)).json()

    assert [run["is_undone"] for run in history["runs"]] == [True, False]


async def test_a_table_that_does_not_exist_has_no_history(admin: httpx.AsyncClient) -> None:
    path = "/api/catalogue/0198c5a0-0000-7000-8000-000000000001/history"

    assert (await admin.get(path)).status_code == 404
