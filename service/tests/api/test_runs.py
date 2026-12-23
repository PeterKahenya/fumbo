"""Runs: numbers, lists, logs, cancelling and re-running (spec 5, 11)."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import psycopg
import pytest

from seed import World
from tests.conftest import Connection, wait_until_blocked
from tests.doubles import RecordingSender
from tests.factories import (
    insert_approval,
    insert_data_table,
    insert_event,
    insert_file,
    insert_operation,
    insert_row,
    insert_run,
    insert_task,
    value_of,
)

AN_ID = "0198c5a0-0000-7000-8000-000000000001"
RATES: dict[str, Any] = {
    "name": "Rates",
    "source": "web_page",
    "source_url": "https://example.com/rates",
    "trigger": "one_off",
}


def run_row(postgresql: Connection, run_id: UUID | str) -> dict[str, Any]:
    columns = ("status", "number", "trigger", "cancel_requested_at", "cancelled_by", "finished_at")
    row = postgresql.execute(
        "SELECT status::text, number, trigger::text, cancel_requested_at, cancelled_by,"
        " finished_at FROM management.runs WHERE id = %s",
        [run_id],
    ).fetchone()
    postgresql.commit()
    assert row is not None
    return dict(zip(columns, row, strict=True))


# --- Starting ------------------------------------------------------------------------------


async def test_saving_a_one_off_task_queues_its_first_run(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    task = (await admin.post("/api/tasks", json=RATES)).json()

    assert (task["latest_run"]["number"], task["latest_run"]["status"]) == (1, "queued")
    run = (await admin.get(f"/api/runs/{task['latest_run']['id']}")).json()
    assert (run["trigger"], run["triggered_by"]) == ("one_off", "admin@example.com")
    assert sender.sent == [("runs.dispatch", (task["id"],))]


async def test_saving_a_recurring_task_starts_nothing(
    admin: httpx.AsyncClient, sender: RecordingSender
) -> None:
    task = RATES | {"trigger": "recurring", "cron": "0 6 * * *"}

    assert (await admin.post("/api/tasks", json=task)).json()["latest_run"] is None
    assert sender.sent == []


async def test_making_a_task_one_off_starts_it(
    admin: httpx.AsyncClient, sender: RecordingSender
) -> None:
    body = RATES | {"trigger": "recurring", "cron": "0 6 * * *"}
    task = (await admin.post("/api/tasks", json=body)).json()

    changed = (await admin.patch(f"/api/tasks/{task['id']}", json={"trigger": "one_off"})).json()
    await admin.patch(f"/api/tasks/{task['id']}", json={"trigger": "one_off", "name": "New"})

    assert changed["latest_run"]["number"] == 1
    assert sender.sent == [("runs.dispatch", (task["id"],))]


async def test_runs_made_at_the_same_moment_get_consecutive_numbers(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task_id = insert_task(postgresql)
    run_id = insert_run(postgresql, task_id, status="failed")

    answers = await asyncio.gather(*(admin.post(f"/api/runs/{run_id}/rerun") for _ in range(4)))

    assert sorted(answer.json()["number"] for answer in answers) == [2, 3, 4, 5]


def test_the_database_refuses_a_second_active_run_of_a_task(postgresql: Connection) -> None:
    task_id = insert_task(postgresql)
    insert_run(postgresql, task_id, status="awaiting_approval")

    with pytest.raises(psycopg.errors.UniqueViolation, match="runs_one_active_per_task"):
        insert_run(postgresql, task_id, dispatched_at=datetime.now(UTC))


async def test_deleting_a_task_cancels_only_its_waiting_runs(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task_id = insert_task(postgresql)
    going = insert_run(postgresql, task_id, status="running")
    waiting = insert_run(postgresql, task_id)
    other = insert_run(postgresql, insert_task(postgresql))

    await admin.delete(f"/api/tasks/{task_id}")

    assert run_row(postgresql, going)["status"] == "running"
    assert run_row(postgresql, waiting)["status"] == "cancelled"
    assert run_row(postgresql, waiting)["finished_at"] is not None
    assert run_row(postgresql, other)["status"] == "queued"
    assert (await admin.get(f"/api/runs/{waiting}")).json()["task"]["is_deleted"] is True


# --- Reading -------------------------------------------------------------------------------


async def test_runs_are_listed_newest_first(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    cbk, knbs = insert_task(postgresql, name="CBK"), insert_task(postgresql, name="KNBS")
    insert_run(postgresql, cbk, status="completed")
    insert_run(postgresql, knbs, status="failed", error="The page could not be opened.")
    insert_run(postgresql, cbk)

    runs = (await admin.get("/api/runs")).json()["runs"]

    assert [(run["task"]["name"], run["number"], run["status"]) for run in runs] == [
        ("CBK", 2, "queued"),
        ("KNBS", 1, "failed"),
        ("CBK", 1, "completed"),
    ]
    assert runs[1]["error"] == "The page could not be opened."


async def test_runs_can_be_filtered_by_task_and_status(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    cbk, knbs = insert_task(postgresql), insert_task(postgresql)
    for status in ("completed", "failed", "queued"):
        insert_run(postgresql, cbk, status=status)
        insert_run(postgresql, knbs, status=status)

    both = {"task_id": str(cbk), "status": ["failed", "queued"]}
    runs = (await admin.get("/api/runs", params=both)).json()["runs"]

    assert [(run["task"]["id"], run["status"]) for run in runs] == [
        (str(cbk), "queued"),
        (str(cbk), "failed"),
    ]


async def test_runs_are_paged(admin: httpx.AsyncClient, postgresql: Connection) -> None:
    task_id = insert_task(postgresql)
    for _ in range(5):
        insert_run(postgresql, task_id, status="completed")

    numbers, before = [], None
    for _ in range(3):
        params = {"limit": "2"} | ({"before": before} if before else {})
        page = (await admin.get("/api/runs", params=params)).json()
        numbers.append([run["number"] for run in page["runs"]])
        before = page["next"]

    assert (numbers, before) == ([[5, 4], [3, 2], [1]], None)


async def test_a_run_says_what_it_read_and_did(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    sections = [{"index": 1, "title": "Rates", "pages": [1, 2]}]
    source_id = insert_row(
        postgresql,
        "sources",
        {
            "kind": "web_page",
            "origin_uri": "https://example.com/rates",
            "sha256": "0" * 64,
            "snapshot_path": "snapshots/" + "0" * 64,
            "size_bytes": 10,
            "sections": sections,
        },
    )
    task_id = insert_task(postgresql, name="CBK")
    first = insert_run(postgresql, task_id, status="failed")
    summary = {"source_unchanged": False, "tables": []}
    run_id = insert_run(
        postgresql,
        task_id,
        status="completed",
        trigger="rerun",
        rerun_of_id=first,
        source_id=source_id,
        summary=summary,
    )
    insert_data_table(postgresql, "rates", "Rates", {}, removed_at=datetime.now(UTC))
    insert_data_table(postgresql, "rates", "Exchange rates", {"usd": "US dollar"})

    run = (await admin.get(f"/api/runs/{run_id}")).json()

    assert (run["task"], run["number"]) == (
        {"id": str(task_id), "name": "CBK", "is_deleted": False},
        2,
    )
    assert run["source"]["origin_uri"] == "https://example.com/rates"
    assert run["source"]["sections"] == sections
    assert run["summary"] == summary
    assert run["rerun_of"] == {"id": str(first), "number": 1}
    assert run["titles"] == {"rates": {"title": "Exchange rates", "columns": {"usd": "US dollar"}}}


async def test_a_runs_events_are_read_in_order_from_where_the_reader_was(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql))
    for seq in (2, 1, 3, 4):
        insert_event(postgresql, run_id, seq, {"text": str(seq)})

    page = (await admin.get(f"/api/runs/{run_id}/events", params={"after": 1, "limit": 2})).json()

    assert [(event["seq"], event["payload"]) for event in page["events"]] == [
        (2, {"text": "2"}),
        (3, {"text": "3"}),
    ]
    assert page["next"] == 3
    rest = (await admin.get(f"/api/runs/{run_id}/events", params={"after": 3})).json()
    assert ([event["seq"] for event in rest["events"]], rest["next"]) == ([4], None)


@pytest.mark.parametrize(
    ("method", "path"), [("GET", ""), ("GET", "/events"), ("POST", "/cancel"), ("POST", "/rerun")]
)
async def test_an_unknown_run_is_not_found(
    admin: httpx.AsyncClient, method: str, path: str
) -> None:
    assert (await admin.request(method, f"/api/runs/{AN_ID}{path}")).status_code == 404


# --- Cancelling ----------------------------------------------------------------------------


async def test_a_waiting_run_is_cancelled_at_once_and_makes_way_for_the_next(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    task_id = insert_task(postgresql)
    run_id = insert_run(postgresql, task_id, dispatched_at=datetime.now(UTC))

    response = await admin.post(f"/api/runs/{run_id}/cancel")

    assert (response.status_code, response.json()["status"]) == (200, "cancelled")
    assert response.json()["cancelled_by"] == "admin@example.com"
    assert run_row(postgresql, run_id)["finished_at"] is not None
    assert sender.sent == [("runs.dispatch", (str(task_id),))]


async def test_a_running_run_is_asked_to_stop(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")

    first = (await admin.post(f"/api/runs/{run_id}/cancel")).json()
    second = (await admin.post(f"/api/runs/{run_id}/cancel")).json()

    assert (first["status"], first["cancelled_by"]) == ("running", "admin@example.com")
    assert first["cancel_requested_at"] is not None
    assert second["cancel_requested_at"] == first["cancel_requested_at"]
    assert sender.sent == []


async def test_cancelling_a_run_that_waits_for_approval_closes_the_approval(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="awaiting_approval")
    approval_id = insert_approval(postgresql, run_id)
    decided = insert_operation(
        postgresql, run_id, 1, approval_id=approval_id, status="rejected", feedback="No."
    )
    undecided = insert_operation(postgresql, run_id, 2, approval_id=approval_id)

    response = await admin.post(f"/api/runs/{run_id}/cancel")

    assert (response.status_code, response.json()["status"]) == (200, "awaiting_approval")
    assert run_row(postgresql, run_id)["cancel_requested_at"] is not None
    query = "SELECT status::text FROM management.{} WHERE id = %s"
    assert value_of(postgresql, query.format("approvals"), approval_id) == "cancelled"
    assert value_of(postgresql, query.format("operations"), decided) == "rejected"
    assert value_of(postgresql, query.format("operations"), undecided) == "cancelled"
    assert sender.sent == [("runs.resume", (str(run_id),))]


async def test_a_decision_just_made_does_not_stop_the_run_from_being_cancelled(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="awaiting_approval")
    insert_approval(postgresql, run_id, status="decided")

    await admin.post(f"/api/runs/{run_id}/cancel")

    assert run_row(postgresql, run_id)["cancel_requested_at"] is not None
    assert value_of(postgresql, "SELECT status::text FROM management.approvals") == "decided"
    assert sender.sent == [("runs.resume", (str(run_id),))]


@pytest.mark.parametrize("status", ["completed", "failed", "cancelled", "rolled_back"])
async def test_a_finished_run_cannot_be_cancelled(
    admin: httpx.AsyncClient, postgresql: Connection, status: str
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status=status)

    response = await admin.post(f"/api/runs/{run_id}/cancel")

    assert (response.status_code, response.json()["code"]) == (409, "run_finished")


async def test_a_run_that_starts_as_it_is_cancelled_is_asked_to_stop(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), dispatched_at=datetime.now(UTC))
    postgresql.execute("UPDATE management.runs SET status = 'running'")

    cancelling = asyncio.create_task(admin.post(f"/api/runs/{run_id}/cancel"))
    await wait_until_blocked(postgresql)
    postgresql.commit()

    assert (await cancelling).json()["status"] == "running"
    assert run_row(postgresql, run_id)["cancel_requested_at"] is not None


# --- Re-running ----------------------------------------------------------------------------


async def test_a_rerun_is_a_new_run_with_the_same_file(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    file_id = insert_file(postgresql, "watched/a.pdf", status="handled")
    task_id = insert_task(postgresql)
    run_id = insert_run(
        postgresql, task_id, status="failed", trigger="file_arrival", trigger_file_id=file_id
    )

    response = await admin.post(f"/api/runs/{run_id}/rerun")

    assert response.status_code == 201
    run = response.json()
    assert (run["number"], run["trigger"], run["status"]) == (2, "rerun", "queued")
    assert run["rerun_of"] == {"id": str(run_id), "number": 1}
    assert (run["trigger_file"], run["triggered_by"]) == ("a.pdf", "admin@example.com")
    assert sender.sent == [("runs.dispatch", (str(task_id),))]


async def test_a_run_that_is_still_going_cannot_be_rerun(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), status="running")

    response = await admin.post(f"/api/runs/{run_id}/rerun")

    assert (response.status_code, response.json()["code"]) == (409, "run_not_finished")


async def test_a_run_of_a_deleted_task_cannot_be_rerun(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    task_id = insert_task(postgresql, deleted_at=datetime.now(UTC))
    run_id = insert_run(postgresql, task_id, status="failed")

    response = await admin.post(f"/api/runs/{run_id}/rerun")

    assert (response.status_code, response.json()["code"]) == (409, "task_deleted")


# --- What it read --------------------------------------------------------------------------


def insert_source(postgresql: Connection, **overrides: Any) -> UUID:
    values: dict[str, Any] = {
        "kind": "web_page",
        "origin_uri": "https://example.com/rates?week=50",
        "sha256": "a" * 64,
        "snapshot_path": "snapshots/" + "a" * 64,
        "mime_type": "text/html",
        "size_bytes": 25,
    }
    return insert_row(postgresql, "sources", values | overrides)


@pytest.mark.parametrize(
    ("source", "name"),
    [
        ({}, "rates.html"),
        ({"origin_uri": "https://example.com/"}, "example.com.html"),
        ({"kind": "file", "origin_uri": "watched/cbk/b 12.pdf", "mime_type": None}, "b 12.pdf"),
    ],
)
async def test_a_snapshot_is_only_ever_a_download(
    admin: httpx.AsyncClient,
    postgresql: Connection,
    files_root: Path,
    source: dict[str, Any],
    name: str,
) -> None:
    source_id = insert_source(postgresql, **source)
    (files_root / "snapshots").mkdir()
    (files_root / "snapshots" / ("a" * 64)).write_bytes(b"<script>alert(1)</script>")

    response = await admin.get(f"/api/sources/{source_id}/snapshot")

    assert (response.status_code, response.content) == (200, b"<script>alert(1)</script>")
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "default-src 'none'; sandbox"
    disposition = httpx.Headers(response.headers)["content-disposition"]
    assert disposition.startswith("attachment")
    assert name.replace(" ", "%20") in disposition


async def test_a_snapshot_that_is_gone_is_not_found(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    source_id = insert_source(postgresql)

    assert (await admin.get(f"/api/sources/{source_id}/snapshot")).status_code == 404
    assert (await admin.get(f"/api/sources/{AN_ID}/snapshot")).status_code == 404


# --- What they changed ---------------------------------------------------------------------


async def test_the_list_says_what_each_run_changed(admin: httpx.AsyncClient, world: World) -> None:
    second, first = (await admin.get("/api/runs")).json()["runs"]

    stored = dict.fromkeys((146, 147), 0)
    for number in stored:
        summary = (await admin.get(f"/api/runs/{world.runs[number]}")).json()["summary"]
        stored[number] = sum(table["inserted"] for table in summary["tables"])
    assert first["changes"] == {
        "inserted": stored[146],
        "updated": 0,
        "deleted": 0,
        "already_stored": 0,
        "structure": 4,
    }
    assert second["changes"] == {
        "inserted": stored[147],
        "updated": 1,
        "deleted": 0,
        "already_stored": 0,
        "structure": 0,
    }


async def test_the_list_counts_runs_by_status(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    rates, prices = insert_task(postgresql), insert_task(postgresql)
    for status in ("completed", "completed", "failed"):
        insert_run(postgresql, rates, status=status)
    insert_run(postgresql, prices, status="running")

    listed = (await admin.get("/api/runs", params={"status": "failed"})).json()
    of_task = (await admin.get("/api/runs", params={"task_id": str(prices)})).json()

    assert len(listed["runs"]) == 1
    assert listed["counts"] == {"completed": 2, "failed": 1, "running": 1}
    assert of_task["counts"] == {"running": 1}
