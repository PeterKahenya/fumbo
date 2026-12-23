"""Raw rows, and where each value came from (spec 10, 13; architecture §4.5)."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest

from seed import World
from tests.conftest import Connection
from tests.factories import (
    insert_approval,
    insert_operation,
    insert_row,
    insert_run,
    insert_task,
    value_of,
)

AN_ID = "0198c5a0-0000-7000-8000-000000000001"


# --- Rows ----------------------------------------------------------------------------------


async def test_rows_are_paged_newest_first_with_columns_in_order_and_no_system_columns(
    without_access: httpx.AsyncClient, world: World
) -> None:
    table = world.tables["exchange_rates"]
    path = f"/api/data/{table.id}/rows"

    first = (await without_access.get(path, params={"limit": 150})).json()
    second = (await without_access.get(path, params={"limit": 150, "before": first["next"]})).json()

    assert [column["title"] for column in first["columns"]] == ["Currency", "Date", "KES per unit"]
    assert first["rows"][0]["id"] == table.rows
    assert len(first["rows"]) == 150
    assert second["rows"][0]["id"] == first["rows"][-1]["id"] - 1
    assert second["rows"][-1] == {"id": 1, "values": ["USD", "2026-09-28", "129.3000"]}
    assert len(first["rows"]) + len(second["rows"]) == table.rows
    assert second["next"] is None


@pytest.mark.parametrize("params", [{"limit": 201}, {"limit": 0}, {"before": 0}, {"before": 2**63}])
async def test_a_page_has_at_most_200_rows(
    without_access: httpx.AsyncClient, world: World, params: dict[str, int]
) -> None:
    path = f"/api/data/{world.tables['exchange_rates'].id}/rows"

    assert (await without_access.get(path, params=params)).status_code == 422


async def test_what_a_run_stored_is_shown_newest_first(
    admin: httpx.AsyncClient, world: World
) -> None:
    response = await admin.get(f"/api/runs/{world.runs[147]}/rows", params={"limit": 2})

    tables = response.json()["tables"]
    assert [table["title"] for table in tables] == [
        "Treasury bill auctions",
        "Exchange rates",
    ]
    rates = tables[1]
    assert [row["values"][:2] for row in rates["rows"]] == [
        ["TZS", "2026-12-17"],
        ["UGX", "2026-12-17"],
    ]
    assert (await admin.get(f"/api/runs/{AN_ID}/rows")).status_code == 404


# --- Provenance ----------------------------------------------------------------------------


async def _provenance(
    browser: httpx.AsyncClient, world: World, row_id: int, column: str
) -> dict[str, Any]:
    table = world.tables["exchange_rates"]
    response = await browser.get(
        f"/api/data/{table.id}/rows/{row_id}/provenance",
        params={"column_id": str(table.columns[column])},
    )
    assert response.status_code == 200, response.json()
    found: dict[str, Any] = response.json()
    return found


def _corrected_row(postgresql: Connection) -> int:
    row_id: int = value_of(postgresql, "SELECT row_id FROM management.row_changes")
    return row_id


async def test_a_value_names_the_run_source_and_section_it_came_from(
    without_access: httpx.AsyncClient, world: World
) -> None:
    provenance = await _provenance(without_access, world, 1, "kes_per_unit")

    assert provenance == {
        "run": {
            "id": str(world.runs[146]),
            "task": {
                "id": str(world.tasks["CBK weekly bulletin"]),
                "name": "CBK weekly bulletin",
                "is_deleted": False,
            },
            "number": 146,
        },
        "stored_at": "2026-12-11T12:31:00Z",
        "source": {
            "kind": "web_page",
            "name": "https://www.example.com/cbk/weekly-bulletin",
            "retrieved_at": "2026-12-11T12:30:00Z",
        },
        "section": {"index": 1, "title": "Exchange rates", "pages": [2, 3]},
        "is_revised": False,
        "pending_revision": None,
    }


async def test_a_corrected_value_names_the_run_that_corrected_it(
    without_access: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    row_id = _corrected_row(postgresql)

    corrected = await _provenance(without_access, world, row_id, "kes_per_unit")
    beside_it = await _provenance(without_access, world, row_id, "currency")

    assert (corrected["run"]["number"], corrected["is_revised"]) == (147, True)
    assert corrected["stored_at"] == "2026-12-18T12:32:00Z"
    assert (beside_it["run"]["number"], beside_it["is_revised"]) == (146, False)


async def test_a_reverted_correction_no_longer_explains_the_value(
    without_access: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    rollback = insert_row(postgresql, "rollbacks", {"run_id": world.runs[147]})
    postgresql.execute("UPDATE management.row_changes SET reverted_by = %s", [rollback])
    postgresql.commit()

    provenance = await _provenance(
        without_access, world, _corrected_row(postgresql), "kes_per_unit"
    )

    assert (provenance["run"]["number"], provenance["is_revised"]) == (146, False)


def _rename_rate_column(postgresql: Connection, world: World, at: str, old: str, new: str) -> int:
    """Journal a rename as the agent does; returns its id."""
    table = world.tables["exchange_rates"]
    postgresql.execute(
        "INSERT INTO management.schema_changes"
        " (run_id, table_id, column_id, change, patch, inverse_patch, ddl, inverse_ddl, applied_at)"
        " VALUES (%s, %s, %s, 'change_column', '[]', '[]', '', %s, %s)",
        [
            world.runs[147],
            table.id,
            table.columns["kes_per_unit"],
            f'ALTER TABLE "data"."exchange_rates" RENAME COLUMN "{new}" TO "{old}"',
            at,
        ],
    )
    change: int = value_of(postgresql, "SELECT max(id) FROM management.schema_changes")
    return change


def _name_rate_column(postgresql: Connection, world: World, name: str) -> None:
    current = value_of(
        postgresql,
        "SELECT name FROM management.data_columns WHERE id = %s",
        world.tables["exchange_rates"].columns["kes_per_unit"],
    )
    postgresql.execute(f'ALTER TABLE data.exchange_rates RENAME COLUMN "{current}" TO "{name}"')
    postgresql.execute(
        "UPDATE management.data_columns SET name = %s WHERE id = %s",
        [name, world.tables["exchange_rates"].columns["kes_per_unit"]],
    )
    postgresql.commit()


async def test_a_correction_is_still_found_after_its_column_was_renamed(
    without_access: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    _name_rate_column(postgresql, world, "mean_rate")
    _rename_rate_column(postgresql, world, "2026-12-19T00:00:00Z", "kes_per_unit", "mean_rate")

    provenance = await _provenance(
        without_access, world, _corrected_row(postgresql), "kes_per_unit"
    )

    assert provenance["run"]["number"] == 147


async def test_a_correction_under_a_name_that_was_rolled_back_is_still_found(
    without_access: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    # Renamed on the 17th, corrected on the 18th, and the rename undone on the 19th.
    _rename_rate_column(postgresql, world, "2026-12-17T00:00:00Z", "kes_per_unit", "mean_rate")
    rollback = insert_row(
        postgresql,
        "rollbacks",
        {
            "run_id": world.runs[147],
            "status": "completed",
            "finished_at": datetime(2026, 12, 19, tzinfo=UTC),
        },
    )
    postgresql.execute(
        "UPDATE management.schema_changes SET reverted_by = %s WHERE change = 'change_column'",
        [rollback],
    )
    postgresql.execute("""UPDATE management.row_changes SET after = '{"mean_rate": "1"}'""")
    postgresql.commit()

    provenance = await _provenance(
        without_access, world, _corrected_row(postgresql), "kes_per_unit"
    )

    assert provenance["run"]["number"] == 147


async def test_another_columns_old_name_is_not_mistaken_for_this_one(
    without_access: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    # The corrected column was called something else then; this one took its name later.
    _rename_rate_column(postgresql, world, "2026-12-19T00:00:00Z", "average", "kes_per_unit")
    postgresql.commit()

    provenance = await _provenance(
        without_access, world, _corrected_row(postgresql), "kes_per_unit"
    )

    assert provenance["run"]["number"] == 146


async def test_a_file_is_named_without_where_it_is_kept(
    without_access: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    postgresql.execute(
        "UPDATE management.sources SET kind = 'file', origin_uri = 'uploads/0198/bulletin.pdf'"
    )
    postgresql.commit()

    provenance = await _provenance(without_access, world, 1, "currency")

    assert (provenance["source"]["kind"], provenance["source"]["name"]) == ("file", "bulletin.pdf")


async def test_only_admins_see_a_revision_that_waits_for_approval(
    admin: httpx.AsyncClient,
    without_access: httpx.AsyncClient,
    world: World,
    postgresql: Connection,
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="awaiting_approval")
    approval_id = insert_approval(postgresql, run_id)
    insert_operation(
        postgresql,
        run_id,
        1,
        approval_id=approval_id,
        kind="update_rows",
        target_rows=[{"row_id": 1, "hash": ""}],
        preview={
            "table_id": str(world.tables["exchange_rates"].id),
            "values": {"kes_per_unit": "131.0000"},
        },
    )

    seen_by_admin = await _provenance(admin, world, 1, "kes_per_unit")
    seen_by_explorer = await _provenance(without_access, world, 1, "kes_per_unit")

    assert seen_by_admin["pending_revision"] == {
        "approval_id": str(approval_id),
        "value": "131.0000",
    }
    assert seen_by_explorer["pending_revision"] is None
    assert (await _provenance(admin, world, 1, "currency"))["pending_revision"] is None
    assert (await _provenance(admin, world, 2, "kes_per_unit"))["pending_revision"] is None


async def test_a_row_or_column_that_is_not_there_is_not_found(
    without_access: httpx.AsyncClient, world: World
) -> None:
    table = world.tables["exchange_rates"]

    async def _status(row_id: int, column_id: UUID | str) -> int:
        path = f"/api/data/{table.id}/rows/{row_id}/provenance"
        return (await without_access.get(path, params={"column_id": str(column_id)})).status_code

    assert await _status(99_999, table.columns["currency"]) == 404
    assert await _status(1, AN_ID) == 404
    assert await _status(1, world.tables["currencies"].columns["code"]) == 404
