"""Home and search (spec 13, plan F21)."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from seed import World
from tests.conftest import Connection
from tests.factories import (
    insert_approval,
    insert_event,
    insert_file,
    insert_row,
    insert_run,
    insert_task,
)

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


async def _home(browser: httpx.AsyncClient) -> dict[str, Any]:
    response = await browser.get("/api/home")
    assert response.status_code == 200, response.json()
    home: dict[str, Any] = response.json()
    return home


async def test_home_leads_with_the_chosen_dashboard_and_what_changed(
    admin: httpx.AsyncClient, without_access: httpx.AsyncClient, world: World
) -> None:
    made = (await admin.post("/api/dashboards", json={"title": "Macro weekly"})).json()
    for table in ("currencies", "domestic_debt"):
        spec = {"kind": "raw_rows", "table_id": str(world.tables[table].id)}
        await admin.post(
            f"/api/dashboards/{made['id']}/widgets", json={"title": "Rows", "spec": spec}
        )
    await admin.post(f"/api/dashboards/{made['id']}/publish")
    await admin.patch("/api/settings", json={"home_dashboard_id": made["id"]})
    own = (await without_access.post("/api/dashboards", json={"title": "My own"})).json()

    home = await _home(without_access)

    assert home["dashboard"]["title"] == "Macro weekly"
    assert len(home["dashboard"]["widgets"]) == 1
    assert [t["title"] for t in home["recent_tables"]] == [
        "Exchange rates",
        "Treasury bill auctions",
        "Currencies",
    ]
    assert home["recent_tables"][0]["last_change"] == {"inserted": 20, "updated": 1, "deleted": 0}
    assert home["recent_tables"][2]["last_change"] == {"inserted": 5, "updated": 0, "deleted": 0}
    assert {d["id"] for d in home["dashboards"]} == {own["id"], made["id"]}


async def test_explorers_are_told_nothing_of_runs(
    without_access: httpx.AsyncClient, world: World
) -> None:
    assert set(await _home(without_access)) == {"dashboard", "recent_tables", "dashboards"}


async def test_admins_see_what_is_running_and_what_waits_for_them(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task = insert_task(postgresql, name="EPRA pump prices")
    run = insert_run(postgresql, task, status="running", started_at=NOW)
    steps = [
        {"content": "Read the outline", "status": "completed"},
        {"content": "Store the prices", "status": "in_progress"},
        {"content": "Check", "status": "pending"},
    ]
    insert_event(postgresql, run, 1, {"steps": steps[:1]}, type="plan")
    insert_event(postgresql, run, 2, {"steps": steps}, type="plan")
    waiting = insert_run(
        postgresql, insert_task(postgresql), status="awaiting_approval", started_at=NOW
    )
    soonest = NOW + timedelta(minutes=5)
    insert_approval(postgresql, waiting, expires_at=soonest)
    insert_file(postgresql, "watched/kra_revenue.pdf")
    insert_file(postgresql, "watched/old.pdf", status="ignored")

    work = (await _home(admin))["admin"]

    [first, second] = work["active_runs"]
    assert (first["run"]["id"], first["progress"]) == (str(waiting), None)
    assert second["run"]["task"]["name"] == "EPRA pump prices"
    assert second["progress"] == {"done": 1, "total": 3, "current": "Store the prices"}
    assert work["approvals"] == {"count": 1, "soonest_expires_at": "2026-12-18T12:05:00Z"}
    assert work["unhandled_files"] == {"count": 1, "latest_name": "kra_revenue.pdf"}


async def test_nothing_going_on_is_shown_as_nothing(admin: httpx.AsyncClient) -> None:
    home = await _home(admin)

    assert home == {
        "dashboard": None,
        "recent_tables": [],
        "dashboards": [],
        "admin": {
            "active_runs": [],
            "approvals": {"count": 0, "soonest_expires_at": None},
            "unhandled_files": {"count": 0, "latest_name": None},
            "activity": [],
        },
    }


async def test_recent_activity_is_newest_first(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    def _at(minutes: int) -> datetime:
        return NOW + timedelta(minutes=minutes)

    task = insert_task(postgresql, name="KNBS CPI release")
    done = insert_run(postgresql, task, status="rolled_back", started_at=_at(0), finished_at=_at(1))
    insert_run(
        postgresql, task, status="failed", started_at=_at(2), finished_at=_at(3), error="Page 7."
    )
    insert_run(postgresql, task, status="cancelled", finished_at=_at(4))
    paused = insert_run(postgresql, task, status="awaiting_approval", started_at=_at(5))
    insert_approval(postgresql, paused, requested_at=_at(6))
    rollback = {"run_id": done, "status": "completed", "finished_at": _at(7)}
    insert_row(postgresql, "rollbacks", rollback)

    activity = (await _home(admin))["admin"]["activity"]

    assert [(a["kind"], a["run"]["number"]) for a in activity] == [
        ("rolled_back", 1),
        ("waiting", 4),
        ("started", 4),
        ("cancelled", 3),
        ("failed", 2),
        ("started", 2),
        ("completed", 1),
        ("started", 1),
    ]
    assert activity[4]["detail"] == "Page 7."


# --- Search --------------------------------------------------------------------------------


async def _search(browser: httpx.AsyncClient, q: str) -> dict[str, Any]:
    response = await browser.get("/api/search", params={"q": q})
    assert response.status_code == 200, response.json()
    found: dict[str, Any] = response.json()
    return found


async def test_search_finds_tables_and_dashboards(
    admin: httpx.AsyncClient, with_access: httpx.AsyncClient, world: World
) -> None:
    for title in ("Exchange watch", "100% mine"):
        await with_access.post("/api/dashboards", json={"title": title})
    await admin.post("/api/dashboards", json={"title": "Exchange notes of an admin"})

    found = await _search(with_access, "exchange")

    assert [t["title"] for t in found["tables"]] == ["Exchange rates"]
    assert [d["title"] for d in found["dashboards"]] == ["Exchange watch"]
    assert set(found) == {"tables", "dashboards"}
    assert [d["title"] for d in (await _search(with_access, "%"))["dashboards"]] == ["100% mine"]


@pytest.mark.parametrize("q", ["bulletin 147", "bulletin #147", "BULLETIN 147", "147"])
async def test_admins_find_a_run_by_its_task_and_number(
    admin: httpx.AsyncClient, world: World, q: str
) -> None:
    found = await _search(admin, q)

    assert [(r["task"]["name"], r["number"]) for r in found["runs"]] == [
        ("CBK weekly bulletin", 147)
    ]


async def test_admins_find_a_task_with_its_latest_runs(
    admin: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    insert_task(postgresql, name="Weekly but gone", deleted_at=NOW)

    found = await _search(admin, "weekly")

    assert [t["name"] for t in found["tasks"]] == ["CBK weekly bulletin"]
    assert [r["number"] for r in found["runs"]] == [147, 146]


async def test_searching_for_nothing_finds_nothing(admin: httpx.AsyncClient, world: World) -> None:
    assert await _search(admin, "  ") == {"tables": [], "dashboards": [], "tasks": [], "runs": []}
    assert (await _search(admin, "bulletin 99999999999999999999"))["runs"] == []
