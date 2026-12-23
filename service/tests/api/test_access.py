"""Choosing which explorers see which tables (spec 12)."""

from uuid import UUID

import httpx
import pytest

from seed import ADMIN, EXPLORER, GRANTED_EXPLORER, SUPERUSER, World
from tests.conftest import Connection
from tests.factories import insert_data_table, value_of

AN_ID = "0198c5a0-0000-7000-8000-000000000001"


async def _titles(browser: httpx.AsyncClient) -> list[str]:
    return [t["title"] for t in (await browser.get("/api/catalogue")).json()["tables"]]


OPEN_TABLES = ["Currencies", "Exchange rates", "Treasury bill auctions"]
ALL_TABLES = ["Currencies", "Domestic debt", "Exchange rates", "Treasury bill auctions"]


async def test_admins_see_every_table_and_explorers_what_is_open_or_granted(
    admin: httpx.AsyncClient, with_access: httpx.AsyncClient, without_access: httpx.AsyncClient
) -> None:
    assert await _titles(admin) == ALL_TABLES
    assert await _titles(with_access) == ALL_TABLES
    assert await _titles(without_access) == OPEN_TABLES


async def test_a_removed_table_is_seen_by_nobody(
    admin: httpx.AsyncClient, with_access: httpx.AsyncClient, postgresql: Connection
) -> None:
    postgresql.execute("UPDATE management.data_tables SET removed_at = now()")
    postgresql.commit()

    assert await _titles(admin) == []
    assert await _titles(with_access) == []


async def test_access_lists_each_explorer_with_the_tables_they_were_given(
    admin: httpx.AsyncClient, world: World
) -> None:
    listed = (await admin.get("/api/access")).json()["explorers"]

    assert [(e["name"], e["email"], e["table_ids"]) for e in listed] == [
        ("Cynthia Mwangi", GRANTED_EXPLORER, [str(world.tables["domestic_debt"].id)]),
        ("Daudi Kiptoo", EXPLORER, []),
    ]


async def test_an_explorers_access_is_replaced_as_a_whole(
    admin: httpx.AsyncClient, with_access: httpx.AsyncClient, world: World
) -> None:
    path = f"/api/access/{world.people[GRANTED_EXPLORER]}"
    bills = str(world.tables["treasury_bill_auctions"].id)

    response = await admin.put(path, json={"table_ids": [bills]})

    assert (response.status_code, response.json()["table_ids"]) == (200, [bills])
    assert (await admin.get(path)).json()["table_ids"] == [bills]
    assert await _titles(with_access) == OPEN_TABLES


async def test_access_to_a_removed_table_comes_back_with_it(
    admin: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    path = f"/api/access/{world.people[GRANTED_EXPLORER]}"
    debt = world.tables["domestic_debt"].id
    postgresql.execute("UPDATE management.data_tables SET removed_at = now() WHERE id = %s", [debt])
    postgresql.commit()

    assert (await admin.put(path, json={"table_ids": []})).json()["table_ids"] == []

    assert value_of(postgresql, "SELECT table_id FROM management.table_grants") == debt


@pytest.mark.parametrize("email", [ADMIN, SUPERUSER])
async def test_only_explorers_are_given_access(
    admin: httpx.AsyncClient, world: World, email: str
) -> None:
    response = await admin.put(f"/api/access/{world.people[email]}", json={"table_ids": []})

    assert (response.status_code, response.json()["code"]) == (422, "not_an_explorer")
    assert (await admin.get(f"/api/access/{world.people[email]}")).status_code == 422


async def test_access_to_a_table_that_does_not_exist_is_refused(
    admin: httpx.AsyncClient, world: World
) -> None:
    path = f"/api/access/{world.people[EXPLORER]}"

    response = await admin.put(path, json={"table_ids": [AN_ID]})

    assert (response.status_code, list(response.json()["fields"])) == (422, ["table_ids"])
    assert (await admin.put(f"/api/access/{AN_ID}", json={"table_ids": []})).status_code == 404
    assert (await admin.get(f"/api/access/{AN_ID}")).status_code == 404


async def test_an_admin_opens_a_table_to_every_explorer(
    admin: httpx.AsyncClient, without_access: httpx.AsyncClient, world: World
) -> None:
    path = f"/api/catalogue/{world.tables['domestic_debt'].id}"

    response = await admin.patch(path, json={"visibility": "all"})

    assert (response.status_code, response.json()["visibility"]) == (200, "all")
    assert await _titles(without_access) == ALL_TABLES
    unknown = await admin.patch(f"/api/catalogue/{AN_ID}", json={"visibility": "all"})
    assert unknown.status_code == 404


async def test_a_table_that_is_not_there_yet_is_told_plainly(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    # Described, but gone from the data store: as when the agent changes it at that moment.
    table_id: UUID = insert_data_table(postgresql, "fuel_prices", "Fuel prices", {"town": "Town"})

    response = await admin.get(f"/api/data/{table_id}/rows")

    assert (response.status_code, response.json()["code"]) == (409, "table_changed")
