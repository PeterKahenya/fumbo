"""Personal and shared dashboards (spec 13, plan F20.1)."""

import asyncio
from typing import Any
from uuid import uuid4

import httpx
import pytest

from crud import dashboards as dashboards_crud
from seed import World
from tests.conftest import Connection, wait_until_blocked
from tests.factories import value_of

AN_ID = "0198c5a0-0000-7000-8000-000000000001"


def _count(world: World, table: str = "currencies") -> dict[str, Any]:
    return {
        "title": f"How many {table}",
        "spec": {
            "kind": "stat",
            "query": {"table_id": str(world.tables[table].id), "select": [{"agg": "count"}]},
            "value": 0,
        },
    }


async def _make(browser: httpx.AsyncClient, *widgets: dict[str, Any]) -> dict[str, Any]:
    made = await browser.post("/api/dashboards", json={"title": "Macro weekly"})
    assert made.status_code == 201, made.json()
    path = f"/api/dashboards/{made.json()['id']}"
    for widget in widgets:
        added = await browser.post(f"{path}/widgets", json=widget)
        assert added.status_code == 201, added.json()
    dashboard: dict[str, Any] = (await browser.get(path)).json()
    return dashboard


async def test_a_new_dashboard_is_the_users_own(
    with_access: httpx.AsyncClient, without_access: httpx.AsyncClient, world: World
) -> None:
    made = await _make(with_access)

    assert {k: made[k] for k in ("title", "scope", "author", "time_range", "can_edit")} == {
        "title": "Macro weekly",
        "scope": "personal",
        "author": "Cynthia Mwangi",
        "time_range": "all",
        "can_edit": True,
    }
    listed = (await with_access.get("/api/dashboards")).json()["dashboards"]
    assert [d["id"] for d in listed] == [made["id"]]
    assert (await without_access.get("/api/dashboards")).json() == {"dashboards": []}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"title": "Mine now"}),
        ("DELETE", "", None),
        ("POST", "/publish", None),
        ("POST", "/unpublish", None),
        ("POST", "/widgets", "a widget"),
        ("PATCH", "/widgets/{widget}", {"title": "Mine now"}),
        ("DELETE", "/widgets/{widget}", None),
        ("GET", "/widgets/{widget}/data", None),
    ],
)
async def test_someone_elses_dashboard_is_not_found_even_by_admins(
    with_access: httpx.AsyncClient,
    admin: httpx.AsyncClient,
    world: World,
    method: str,
    path: str,
    body: Any,
) -> None:
    theirs = await _make(with_access, _count(world))
    own = await _make(admin, _count(world))
    widget = theirs["widgets"][0]["id"]
    json = _count(world) if body == "a widget" else body

    for dashboard in (theirs["id"], own["id"] if "{widget}" in path else theirs["id"]):
        url = f"/api/dashboards/{dashboard}{path.format(widget=widget)}"
        assert (await admin.request(method, url, json=json)).status_code == 404

    assert (await with_access.get(f"/api/dashboards/{theirs['id']}")).json() == theirs


async def test_a_shared_dashboard_is_seen_by_everyone_without_what_is_hidden_from_them(
    admin: httpx.AsyncClient,
    with_access: httpx.AsyncClient,
    without_access: httpx.AsyncClient,
    world: World,
) -> None:
    made = await _make(admin, _count(world), _count(world, "domestic_debt"))
    path = f"/api/dashboards/{made['id']}"

    published = await admin.post(f"{path}/publish")

    assert published.json()["scope"] == "shared"
    assert len((await with_access.get(path)).json()["widgets"]) == 2
    seen = (await without_access.get(path)).json()
    assert [w["title"] for w in seen["widgets"]] == ["How many currencies"]
    assert seen["can_edit"] is False
    hidden = made["widgets"][1]["id"]
    assert (await without_access.get(f"{path}/widgets/{hidden}/data")).status_code == 404


async def test_only_admins_change_what_is_shared(
    admin: httpx.AsyncClient,
    superuser: httpx.AsyncClient,
    explorer: httpx.AsyncClient,
    world: World,
) -> None:
    made = await _make(admin, _count(world))
    path = f"/api/dashboards/{made['id']}"
    await admin.post(f"{path}/publish")

    for method, url, body in (
        ("PATCH", path, {"title": "Mine"}),
        ("DELETE", path, None),
        ("POST", f"{path}/widgets", _count(world)),
        ("DELETE", f"{path}/widgets/{made['widgets'][0]['id']}", None),
    ):
        assert (await explorer.request(method, url, json=body)).status_code == 403
    renamed = await superuser.patch(path, json={"title": "Weekly"})
    assert renamed.json()["title"] == "Weekly"


async def test_what_is_no_longer_shared_is_its_authors_again(
    admin: httpx.AsyncClient, superuser: httpx.AsyncClient, world: World
) -> None:
    made = await _make(admin)
    path = f"/api/dashboards/{made['id']}"
    await admin.post(f"{path}/publish")
    await admin.patch("/api/settings", json={"home_dashboard_id": made["id"]})

    assert (await superuser.post(f"{path}/unpublish")).status_code == 204

    assert (await superuser.get(path)).status_code == 404
    assert (await admin.get(path)).json()["scope"] == "personal"
    assert (await admin.get("/api/settings")).json()["home_dashboard_id"] is None


async def test_layout_changes_are_saved_together(
    with_access: httpx.AsyncClient, world: World
) -> None:
    made = await _make(with_access, _count(world), _count(world, "exchange_rates"))
    path = f"/api/dashboards/{made['id']}"
    first, second = (w["id"] for w in made["widgets"])
    layout = [
        {"id": first, "x": 6, "y": 0, "w": 6, "h": 3},
        {"id": second, "x": 0, "y": 0, "w": 6, "h": 3},
    ]

    saved = await with_access.patch(path, json={"layout": layout, "time_range": "1y"})

    assert saved.status_code == 200
    again = (await with_access.get(path)).json()
    assert [{"id": w["id"], **w["layout"]} for w in again["widgets"]] == layout
    assert again["time_range"] == "1y"
    assert again["updated_at"] > made["updated_at"]


async def test_a_widget_goes_beside_the_last_one_if_there_is_room(
    with_access: httpx.AsyncClient, world: World
) -> None:
    note = {"title": "A note", "spec": {"kind": "text", "text": "Provisional."}}
    counts = [_count(world)] * 3

    made = await _make(with_access, *counts, note, _count(world))

    places = [(w["layout"]["x"], w["layout"]["y"]) for w in made["widgets"]]
    assert places == [(0, 0), (3, 0), (6, 0), (0, 2), (6, 2)]


@pytest.mark.parametrize(
    "place",
    [
        {"x": 8, "y": 0, "w": 6, "h": 3},
        {"x": -1, "y": 0, "w": 6, "h": 3},
        {"x": 0, "y": 0, "w": 0, "h": 3},
    ],
)
async def test_a_widget_cannot_leave_the_grid(
    with_access: httpx.AsyncClient, world: World, place: dict[str, int]
) -> None:
    made = await _make(with_access, _count(world))
    layout = [{"id": made["widgets"][0]["id"], **place}]

    refused = await with_access.patch(f"/api/dashboards/{made['id']}", json={"layout": layout})

    assert refused.status_code == 422


async def test_moving_a_widget_of_another_dashboard_moves_nothing(
    with_access: httpx.AsyncClient, world: World
) -> None:
    mine, other = await _make(with_access, _count(world)), await _make(with_access, _count(world))
    place = {"x": 1, "y": 1, "w": 2, "h": 2}
    layout = [{"id": d["widgets"][0]["id"], **place} for d in (mine, other)]

    refused = await with_access.patch(f"/api/dashboards/{mine['id']}", json={"layout": layout})

    assert refused.status_code == 404
    assert (await with_access.get(f"/api/dashboards/{mine['id']}")).json() == mine


async def test_the_tables_a_widget_reads_follow_its_spec(
    admin: httpx.AsyncClient, without_access: httpx.AsyncClient, world: World
) -> None:
    made = await _make(admin, _count(world))
    path = f"/api/dashboards/{made['id']}"
    widget = f"{path}/widgets/{made['widgets'][0]['id']}"
    await admin.post(f"{path}/publish")

    changed = await admin.patch(widget, json=_count(world, "domestic_debt"))

    assert changed.json()["title"] == "How many domestic_debt"
    assert (await without_access.get(path)).json()["widgets"] == []

    text = {"spec": {"kind": "text", "text": "Nothing hidden here."}}
    assert (await admin.patch(widget, json=text)).json()["kind"] == "text"
    assert len((await without_access.get(path)).json()["widgets"]) == 1


async def test_a_widget_needs_tables_the_user_can_see_and_columns_that_exist(
    without_access: httpx.AsyncClient, world: World
) -> None:
    made = await _make(without_access, _count(world))
    path = f"/api/dashboards/{made['id']}/widgets"
    wrong = _count(world)
    wrong["spec"]["query"]["select"] = [{"column_id": AN_ID, "agg": "max"}]

    assert (await without_access.post(path, json=_count(world, "domestic_debt"))).status_code == 404
    assert (await without_access.post(path, json=wrong)).status_code == 422
    changed = await without_access.patch(
        f"{path}/{made['widgets'][0]['id']}", json=_count(world, "domestic_debt")
    )
    assert changed.status_code == 404


async def test_a_widget_is_removed(with_access: httpx.AsyncClient, world: World) -> None:
    made = await _make(with_access, _count(world))
    path = f"/api/dashboards/{made['id']}"

    removed = await with_access.delete(f"{path}/widgets/{made['widgets'][0]['id']}")

    assert removed.status_code == 204
    assert (await with_access.get(path)).json()["widgets"] == []


async def test_a_dashboard_is_deleted_with_its_widgets(
    admin: httpx.AsyncClient, world: World, postgresql: Connection
) -> None:
    made = await _make(admin, _count(world))
    await admin.post(f"/api/dashboards/{made['id']}/publish")
    await admin.patch("/api/settings", json={"home_dashboard_id": made["id"]})

    assert (await admin.delete(f"/api/dashboards/{made['id']}")).status_code == 204

    assert value_of(postgresql, "SELECT count(*) FROM management.widget_tables") == 0
    assert (await admin.get("/api/settings")).json()["home_dashboard_id"] is None


async def test_a_widgets_data_is_of_the_dashboards_time_range(
    with_access: httpx.AsyncClient, world: World, time_machine: Any
) -> None:
    time_machine.move_to("2026-12-18T12:00:00Z", tick=True)
    made = await _make(with_access, _count(world, "treasury_bill_auctions"))
    path = f"/api/dashboards/{made['id']}"
    data = f"{path}/widgets/{made['widgets'][0]['id']}/data"

    async def _rows(**params: str) -> Any:
        return (await with_access.get(data, params=params)).json()["rows"]

    assert await _rows() == [[180]]
    await with_access.patch(path, json={"time_range": "1m"})
    assert await _rows() == [[15]]  # five weeks' auctions, from 18 November
    assert await _rows(time_range="3m") == [[39]]
    assert await _rows(time_range="all") == [[180]]


async def test_a_widget_without_a_query_has_no_data(
    with_access: httpx.AsyncClient, world: World
) -> None:
    note = {"title": "Note", "spec": {"kind": "text", "text": "Hello"}}
    made = await _make(with_access, note)
    url = f"/api/dashboards/{made['id']}/widgets/{made['widgets'][0]['id']}/data"

    assert (await with_access.get(url)).status_code == 422


async def test_pinned_answers_go_to_one_dashboard(with_access: httpx.AsyncClient) -> None:
    first, second = await _make(with_access), await _make(with_access)

    for dashboard in (first, second):
        path = f"/api/dashboards/{dashboard['id']}"
        assert (await with_access.patch(path, json={"is_default": True})).status_code == 200

    listed = (await with_access.get("/api/dashboards")).json()["dashboards"]
    assert {d["id"]: d["is_default"] for d in listed} == {first["id"]: False, second["id"]: True}


async def test_a_view_of_a_table_that_is_now_hidden_is_not_told(
    admin: httpx.AsyncClient, with_access: httpx.AsyncClient, world: World
) -> None:
    table = world.tables["domestic_debt"].id
    view = (await with_access.get(f"/api/catalogue/{table}/view")).json()
    assert len((await with_access.get("/api/dashboards")).json()["dashboards"]) == 1

    explorer = world.people["cynthia.mwangi@example.com"]
    await admin.put(f"/api/access/{explorer}", json={"table_ids": []})

    assert (await with_access.get("/api/dashboards")).json()["dashboards"] == []
    assert (await with_access.get(f"/api/dashboards/{view['id']}")).status_code == 404


async def test_a_shared_view_of_a_table_becomes_an_ordinary_dashboard(
    admin: httpx.AsyncClient, world: World
) -> None:
    path = f"/api/catalogue/{world.tables['currencies'].id}/view"
    view = (await admin.get(path)).json()

    shared = (await admin.post(f"/api/dashboards/{view['id']}/publish")).json()

    assert (shared["scope"], shared["table_id"]) == ("shared", None)
    assert (await admin.get(path)).json()["id"] != view["id"]
    assert (await admin.post(f"/api/dashboards/{view['id']}/unpublish")).status_code == 204


@pytest.mark.parametrize("which", ["personal", "unknown"])
async def test_home_leads_only_with_a_shared_dashboard(
    admin: httpx.AsyncClient, which: str
) -> None:
    chosen = (await _make(admin))["id"] if which == "personal" else str(uuid4())

    refused = await admin.patch("/api/settings", json={"home_dashboard_id": chosen})

    assert refused.status_code == 422
    assert "home_dashboard_id" in refused.json()["fields"]


async def test_home_can_go_without_a_dashboard(admin: httpx.AsyncClient) -> None:
    made = await _make(admin)
    await admin.post(f"/api/dashboards/{made['id']}/publish")
    chosen = await admin.patch("/api/settings", json={"home_dashboard_id": made["id"]})
    assert chosen.json()["home_dashboard_id"] == made["id"]

    cleared = await admin.patch("/api/settings", json={"home_dashboard_id": None})

    assert cleared.json()["home_dashboard_id"] is None


async def test_dashboards_and_widgets_have_limits(
    with_access: httpx.AsyncClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dashboards_crud, "MAX_WIDGETS", 1)
    monkeypatch.setattr(dashboards_crud, "MAX_DASHBOARDS", 1)
    made = await _make(with_access, _count(world))

    another = await with_access.post("/api/dashboards", json={"title": "Another"})
    widget = await with_access.post(f"/api/dashboards/{made['id']}/widgets", json=_count(world))

    assert (another.status_code, another.json()["code"]) == (409, "too_many")
    assert (widget.status_code, widget.json()["code"]) == (409, "too_many")


async def test_unsharing_waits_for_a_choice_of_home_dashboard(
    admin: httpx.AsyncClient, superuser: httpx.AsyncClient, postgresql: Connection
) -> None:
    made = await _make(admin)
    await admin.post(f"/api/dashboards/{made['id']}/publish")
    postgresql.execute("SELECT 1 FROM management.system_settings FOR UPDATE")

    choosing = asyncio.create_task(
        admin.patch("/api/settings", json={"home_dashboard_id": made["id"]})
    )
    await wait_until_blocked(postgresql)
    unsharing = asyncio.create_task(superuser.post(f"/api/dashboards/{made['id']}/unpublish"))
    await asyncio.sleep(0.1)
    postgresql.commit()
    await asyncio.gather(choosing, unsharing)

    assert (await admin.get("/api/settings")).json()["home_dashboard_id"] is None


# --- How much is on them -------------------------------------------------------------------


async def test_a_dashboard_counts_the_widgets_the_reader_sees_and_those_they_do_not(
    admin: httpx.AsyncClient,
    with_access: httpx.AsyncClient,
    without_access: httpx.AsyncClient,
    world: World,
) -> None:
    made = await _make(admin, _count(world), _count(world, "domestic_debt"))
    path = f"/api/dashboards/{made['id']}"
    await admin.post(f"{path}/publish")

    for browser, seen, hidden in ((with_access, 2, 0), (without_access, 1, 1)):
        [listed] = (await browser.get("/api/dashboards")).json()["dashboards"]
        opened = (await browser.get(path)).json()
        assert (listed["widget_count"], listed["pinned_count"]) == (seen, 0)
        assert (opened["widget_count"], opened["hidden_widget_count"]) == (seen, hidden)
