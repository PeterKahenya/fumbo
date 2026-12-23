"""Creating, listing, changing and deleting tasks (spec 5)."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import psycopg
import pytest
import time_machine

from seed import World
from tests.conftest import AddPerson, Connection, sign_in
from tests.doubles import RecordingSender
from tests.factories import insert_file, insert_run, insert_task, value_of

NAIROBI = ZoneInfo("Africa/Nairobi")
THURSDAY = datetime(2026, 12, 17, 10, 0, tzinfo=NAIROBI)
AN_ID = "0198c5a0-0000-7000-8000-000000000001"

BULLETIN: dict[str, Any] = {
    "name": "CBK weekly bulletin",
    "description": "Exchange rates and Treasury bills.",
    "source": "web_page",
    "source_url": "https://www.centralbank.go.ke/weekly-bulletin/",
    "trigger": "recurring",
    "cron": "30 15 * * 5",
    "timezone": "Africa/Nairobi",
    "special_instructions": "Rates are in Kenyan shillings.",
}
ARRIVALS: dict[str, Any] = {
    "name": "KNBS releases",
    "source": "watched",
    "watch_pattern": "knbs/**/*.pdf",
    "trigger": "file_arrival",
}


def without(task: dict[str, Any], *names: str) -> dict[str, Any]:
    return {name: value for name, value in task.items() if name not in names}


async def test_a_task_is_saved_as_given(admin: httpx.AsyncClient, postgresql: Connection) -> None:
    response = await admin.post("/api/tasks", json=BULLETIN)

    assert response.status_code == 201
    saved = (await admin.get(f"/api/tasks/{response.json()['id']}")).json()
    assert {name: saved[name] for name in BULLETIN} == BULLETIN
    assert saved["is_enabled"] is True
    creator = value_of(
        postgresql,
        "SELECT u.email FROM management.tasks t JOIN management.users u ON u.id = t.created_by",
    )
    assert creator == "admin@example.com"


async def test_the_next_run_is_worked_out_in_the_tasks_time_zone(admin: httpx.AsyncClient) -> None:
    with time_machine.travel(THURSDAY, tick=False):
        task = (await admin.post("/api/tasks", json=BULLETIN)).json()

    assert task["next_run_at"] == "2026-12-18T12:30:00Z"


@pytest.mark.parametrize(
    ("now", "next_run"),
    [
        (datetime(2027, 3, 25, 12, tzinfo=UTC), "2027-03-26T15:30:00Z"),
        (datetime(2027, 3, 27, 12, tzinfo=UTC), "2027-04-02T14:30:00Z"),  # the clocks went forward
        (datetime(2027, 10, 30, 12, tzinfo=UTC), "2027-11-05T15:30:00Z"),  # and back
    ],
)
async def test_a_schedule_keeps_its_time_of_day_when_the_clocks_change(
    client: httpx.AsyncClient, add_person: AddPerson, now: datetime, next_run: str
) -> None:
    person = add_person("admin")
    with time_machine.travel(now, tick=False):
        sign_in(client, person)  # a session made now would have ended by then
        task = (
            await client.post("/api/tasks", json=BULLETIN | {"timezone": "Europe/London"})
        ).json()

    assert task["next_run_at"] == next_run


async def test_a_file_arrival_task_has_no_next_run(admin: httpx.AsyncClient) -> None:
    task = (await admin.post("/api/tasks", json=ARRIVALS)).json()

    assert (task["watch_pattern"], task["next_run_at"]) == ("knbs/**/*.pdf", None)


async def test_a_task_can_read_an_uploaded_file(admin: httpx.AsyncClient) -> None:
    upload = await admin.post("/api/files", params={"name": "rates.csv"}, content=b"a,b\n")
    body = {
        "name": "Rates",
        "source": "file",
        "trigger": "one_off",
        "upload_id": upload.json()["id"],
    }

    task = (await admin.post("/api/tasks", json=body)).json()

    assert task["upload"] == {"id": upload.json()["id"], "name": "rates.csv"}


@pytest.mark.parametrize(
    ("task", "field"),
    [
        (BULLETIN | {"trigger": "file_arrival"}, "trigger"),
        (ARRIVALS | {"trigger": "one_off"}, "trigger"),
        (without(ARRIVALS, "watch_pattern"), "watch_pattern"),
        (without(BULLETIN, "cron"), "cron"),
        (without(BULLETIN, "source_url"), "source_url"),
        ({"name": "F", "source": "file", "trigger": "one_off"}, "source_path"),
        (
            {
                "name": "F",
                "source": "file",
                "trigger": "one_off",
                "source_path": "a.csv",
                "upload_id": AN_ID,
            },
            "source_path",
        ),
        ({"name": "F", "source": "file", "trigger": "one_off", "upload_id": AN_ID}, "upload_id"),
        (
            {"name": "F", "source": "file", "trigger": "one_off", "source_path": "../x"},
            "source_path",
        ),
        (BULLETIN | {"source_path": "a.csv"}, "source_path"),
        (ARRIVALS | {"cron": "0 6 * * *"}, "cron"),
        (BULLETIN | {"source_url": "ftp://example.com/a"}, "source_url"),
        (BULLETIN | {"source_url": "https://"}, "source_url"),
        (BULLETIN | {"source_url": "https://[broken"}, "source_url"),
        (BULLETIN | {"source_url": "https://example.com/a\nb"}, "source_url"),
        (BULLETIN | {"name": "two\nlines"}, "name"),
        (BULLETIN | {"source_url": "example.com/rates"}, "source_url"),
        (BULLETIN | {"cron": "every Friday"}, "cron"),
        (BULLETIN | {"cron": "* * * * * *"}, "cron"),
        (BULLETIN | {"cron": "@daily"}, "cron"),
        (BULLETIN | {"cron": "0 0 31 2 *"}, "cron"),
        (BULLETIN | {"timezone": "Nairobi"}, "timezone"),
        (BULLETIN | {"timezone": "../etc/passwd"}, "timezone"),
        (ARRIVALS | {"watch_pattern": "../*.pdf"}, "watch_pattern"),
        (ARRIVALS | {"watch_pattern": "/watched/*.pdf"}, "watch_pattern"),
        (ARRIVALS | {"watch_pattern": "knbs/"}, "watch_pattern"),
        (BULLETIN | {"name": "   "}, "name"),
        (BULLETIN | {"name": "a\0b"}, "name"),
        (BULLETIN | {"special_instructions": "a\0b"}, "special_instructions"),
    ],
)
async def test_a_task_that_breaks_a_rule_is_refused_with_a_sentence_for_the_field(
    admin: httpx.AsyncClient, task: dict[str, Any], field: str
) -> None:
    response = await admin.post("/api/tasks", json=task)

    assert (response.status_code, response.json()["code"]) == (422, "invalid")
    assert response.json()["fields"][field].endswith(".")


@pytest.mark.parametrize(
    ("rule", "columns"),
    [
        ("tasks_file_arrival_iff_watched", {"trigger": "file_arrival"}),
        ("tasks_file_arrival_iff_watched", {"source": "watched", "watch_pattern": "*"}),
        ("tasks_watched_has_pattern", {"source": "watched", "trigger": "file_arrival"}),
        ("tasks_recurring_has_cron", {"trigger": "recurring"}),
        ("tasks_web_page_has_url", {"source_url": None}),
        ("tasks_file_has_one_location", {"source": "file"}),
    ],
)
def test_the_database_refuses_a_task_that_breaks_a_rule(
    postgresql: Connection, rule: str, columns: dict[str, Any]
) -> None:
    with pytest.raises(psycopg.errors.CheckViolation, match=rule):
        insert_task(postgresql, **columns)


async def test_two_tasks_cannot_have_the_same_name(admin: httpx.AsyncClient) -> None:
    await admin.post("/api/tasks", json=BULLETIN)

    response = await admin.post("/api/tasks", json=BULLETIN)

    assert (response.status_code, response.json()["code"]) == (409, "name_taken")
    assert set(response.json()["fields"]) == {"name"}


async def test_a_deleted_task_leaves_the_list_and_frees_its_name(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task = (await admin.post("/api/tasks", json=BULLETIN)).json()

    response = await admin.delete(f"/api/tasks/{task['id']}")

    assert response.status_code == 204
    assert (await admin.get("/api/tasks")).json() == {"tasks": []}
    assert (await admin.get(f"/api/tasks/{task['id']}")).status_code == 404
    assert (await admin.delete(f"/api/tasks/{task['id']}")).status_code == 404
    assert (await admin.post("/api/tasks", json=BULLETIN)).status_code == 201
    assert value_of(postgresql, "SELECT count(*) FROM management.tasks") == 2


async def test_the_list_says_what_each_task_does_and_how_it_last_went(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task_id = insert_task(postgresql, name="Zebra")
    insert_run(postgresql, task_id, status="completed")
    latest = insert_run(postgresql, task_id, status="failed")
    insert_task(postgresql, name="aardvark")

    tasks = (await admin.get("/api/tasks")).json()["tasks"]

    assert [task["name"] for task in tasks] == ["aardvark", "Zebra"]
    assert [task["latest_run"] for task in tasks] == [
        None,
        {"id": str(latest), "number": 2, "status": "failed"},
    ]
    assert (tasks[1]["source"], tasks[1]["trigger"]) == ("web_page", "one_off")


async def test_a_change_keeps_what_is_left_out(admin: httpx.AsyncClient) -> None:
    task = (await admin.post("/api/tasks", json=BULLETIN)).json()

    changed = await admin.patch(f"/api/tasks/{task['id']}", json={"name": "Bulletin"})

    assert changed.status_code == 200
    assert {name: changed.json()[name] for name in BULLETIN} == BULLETIN | {"name": "Bulletin"}


async def test_changing_the_schedule_or_zone_works_out_the_next_run_again(
    admin: httpx.AsyncClient,
) -> None:
    with time_machine.travel(THURSDAY, tick=False):
        task = (await admin.post("/api/tasks", json=BULLETIN)).json()
        path = f"/api/tasks/{task['id']}"
        rescheduled = (await admin.patch(path, json={"cron": "0 6 * * *"})).json()
        moved = (await admin.patch(path, json={"timezone": "UTC"})).json()

    assert rescheduled["next_run_at"] == "2026-12-18T03:00:00Z"
    assert moved["next_run_at"] == "2026-12-18T06:00:00Z"


async def test_a_paused_task_has_no_next_run_until_it_goes_on(admin: httpx.AsyncClient) -> None:
    with time_machine.travel(THURSDAY, tick=False):
        task = (await admin.post("/api/tasks", json=BULLETIN)).json()
        path = f"/api/tasks/{task['id']}"
        paused = (await admin.patch(path, json={"is_enabled": False})).json()
        going = (await admin.patch(path, json={"is_enabled": True})).json()

    assert paused["next_run_at"] is None
    assert going["next_run_at"] == "2026-12-18T12:30:00Z"


async def test_another_change_leaves_a_run_that_is_due_alone(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    due = datetime(2026, 12, 1, tzinfo=UTC)
    task_id = insert_task(postgresql, trigger="recurring", cron="0 6 * * *", next_run_at=due)

    await admin.patch(f"/api/tasks/{task_id}", json={"description": "Daily."})

    assert value_of(postgresql, "SELECT next_run_at FROM management.tasks") == due


async def test_changing_the_source_drops_what_belonged_to_the_old_one(
    admin: httpx.AsyncClient,
) -> None:
    task = (await admin.post("/api/tasks", json=BULLETIN)).json()
    change = {"source": "watched", "trigger": "file_arrival", "watch_pattern": "cbk/*.pdf"}

    changed = (await admin.patch(f"/api/tasks/{task['id']}", json=change)).json()

    assert (changed["source_url"], changed["cron"], changed["next_run_at"]) == (None, None, None)
    assert changed["watch_pattern"] == "cbk/*.pdf"


async def test_a_file_given_by_its_path_can_be_replaced_with_an_upload(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task_id = insert_task(postgresql, source="file", source_url=None, source_path="a.csv")
    upload = await admin.post("/api/files", params={"name": "b.csv"}, content=b"a,b\n")

    changed = await admin.patch(f"/api/tasks/{task_id}", json={"upload_id": upload.json()["id"]})

    assert (changed.status_code, changed.json()["source_path"]) == (200, None)
    assert changed.json()["upload"]["name"] == "b.csv"


async def test_a_watched_file_is_not_an_upload(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    file_id = insert_file(postgresql, "watched/a.pdf")
    body = {"name": "F", "source": "file", "trigger": "one_off", "upload_id": str(file_id)}

    response = await admin.post("/api/tasks", json=body)

    assert (response.status_code, set(response.json()["fields"])) == (422, {"upload_id"})


async def test_a_change_that_breaks_a_rule_changes_nothing(admin: httpx.AsyncClient) -> None:
    task = (await admin.post("/api/tasks", json=BULLETIN)).json()

    response = await admin.patch(
        f"/api/tasks/{task['id']}", json={"name": "New", "trigger": "file_arrival"}
    )

    assert response.status_code == 422
    assert (await admin.get(f"/api/tasks/{task['id']}")).json()["name"] == BULLETIN["name"]


async def test_a_path_through_a_link_that_leads_out_is_refused(
    admin: httpx.AsyncClient, files_root: Path, tmp_path: Path
) -> None:
    (files_root / "out").symlink_to(tmp_path)
    body = {"name": "F", "source": "file", "trigger": "one_off", "source_path": "out/a.csv"}

    response = await admin.post("/api/tasks", json=body)

    assert (response.status_code, set(response.json()["fields"])) == (422, {"source_path"})


async def test_the_list_says_what_each_task_reads_and_how_many_tables_it_fills(
    admin: httpx.AsyncClient, world: World
) -> None:
    listed = (await admin.get("/api/tasks")).json()["tasks"]

    assert [(t["name"], t["source_url"], t["watch_pattern"], t["table_count"]) for t in listed] == [
        ("CBK weekly bulletin", "https://www.example.com/cbk/weekly-bulletin", None, 4),
        ("KNBS CPI release", None, "knbs/*.pdf", 0),
    ]
    one = (await admin.get(f"/api/tasks/{listed[0]['id']}")).json()
    assert (one["created_by"], one["table_count"]) == ("Brian Otieno", 4)


async def test_the_list_names_the_upload_a_task_reads(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    upload = insert_file(postgresql, "uploads/1/bonds.xlsx", origin="upload", status="handled")
    insert_task(postgresql, source="file", source_url=None, upload_id=upload)

    [task] = (await admin.get("/api/tasks")).json()["tasks"]

    assert task["upload"] == {"id": str(upload), "name": "bonds.xlsx"}


async def test_a_task_can_be_run_by_hand(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    task_id = insert_task(postgresql, trigger="recurring", cron="0 9 * * 1", is_enabled=False)

    response = await admin.post(f"/api/tasks/{task_id}/runs")

    assert response.status_code == 201
    run = response.json()
    assert (run["number"], run["trigger"], run["triggered_by"], run["status"]) == (
        1,
        "one_off",
        "admin@example.com",
        "queued",
    )
    assert sender.sent == [("runs.dispatch", (str(task_id),))]


async def test_a_task_that_waits_for_files_cannot_be_run_by_hand(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task_id = insert_task(
        postgresql, source="watched", source_url=None, watch_pattern="a/*", trigger="file_arrival"
    )

    response = await admin.post(f"/api/tasks/{task_id}/runs")

    assert (response.status_code, response.json()["code"]) == (409, "waits_for_files")


async def test_a_deleted_task_cannot_be_run_by_hand(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task_id = insert_task(postgresql, deleted_at=THURSDAY)

    assert (await admin.post(f"/api/tasks/{task_id}/runs")).status_code == 404
