"""Asking for, confirming and dropping rollbacks (spec 10, architecture §5.10)."""

import asyncio
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest

from tests.conftest import Connection
from tests.doubles import RecordingSender
from tests.factories import insert_row, insert_run, insert_task, value_of

AN_ID = "0198c5a0-0000-7000-8000-000000000001"
PLAN: dict[str, Any] = {
    "complete": True,
    "reverts": [{"change": "insert_rows", "table": "Currencies", "column": None, "count": 3}],
    "blocked": [],
    "warnings": [],
}


def finished_run(postgresql: Connection, status: str = "completed") -> UUID:
    return insert_run(postgresql, insert_task(postgresql, name="CBK"), status=status)


def planned(postgresql: Connection, **overrides: Any) -> UUID:
    values = {
        "run_id": finished_run(postgresql),
        "status": "awaiting_confirmation",
        "plan": PLAN,
    }
    return insert_row(postgresql, "rollbacks", values | overrides)


@pytest.mark.parametrize("status", ["completed", "failed", "cancelled"])
async def test_a_finished_run_can_be_rolled_back_once_it_is_planned(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender, status: str
) -> None:
    run_id = finished_run(postgresql, status)

    response = await admin.post(f"/api/runs/{run_id}/rollbacks")

    assert response.status_code == 201
    rollback = response.json()
    assert (rollback["status"], rollback["plan"], rollback["plan_digest"]) == (
        "planning",
        None,
        None,
    )
    assert rollback["requested_by"] == "admin@example.com"
    assert (rollback["run"]["id"], rollback["run"]["task"]["name"]) == (str(run_id), "CBK")
    assert sender.sent == [("runs.plan_rollback", (rollback["id"],))]
    assert (await admin.get(f"/api/runs/{run_id}")).json()["rollback"]["id"] == rollback["id"]


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("queued", "run_not_finished"),
        ("running", "run_not_finished"),
        ("awaiting_approval", "run_not_finished"),
        ("rolled_back", "already_rolled_back"),
    ],
)
async def test_other_runs_cannot_be_rolled_back(
    admin: httpx.AsyncClient, postgresql: Connection, status: str, code: str
) -> None:
    run_id = finished_run(postgresql, status)

    response = await admin.post(f"/api/runs/{run_id}/rollbacks")

    assert (response.status_code, response.json()["code"]) == (409, code)


async def test_a_run_has_one_open_rollback_at_a_time(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    run_id = finished_run(postgresql)

    answers = await asyncio.gather(*(admin.post(f"/api/runs/{run_id}/rollbacks") for _ in range(3)))

    assert sorted(answer.status_code for answer in answers) == [201, 409, 409]
    assert {a.json()["code"] for a in answers if a.status_code == 409} == {"rollback_open"}


async def test_a_partly_rolled_back_run_says_so_and_can_be_rolled_back_again(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    rollback_id = planned(postgresql, status="completed", plan=PLAN | {"complete": False})
    run_id = value_of(postgresql, "SELECT run_id FROM management.rollbacks")

    run = (await admin.get(f"/api/runs/{run_id}")).json()
    listed = (await admin.get("/api/runs")).json()["runs"][0]

    assert (run["status"], run["is_partly_rolled_back"]) == ("completed", True)
    assert run["rollback"]["id"] == str(rollback_id)
    assert listed["is_partly_rolled_back"] is True
    assert (await admin.post(f"/api/runs/{run_id}/rollbacks")).status_code == 201


async def test_confirming_the_plan_shown_starts_the_rollback(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    path = f"/api/rollbacks/{planned(postgresql)}"
    shown = (await admin.get(path)).json()
    assert shown["plan"] == PLAN

    response = await admin.post(f"{path}/confirm", json={"plan_digest": shown["plan_digest"]})

    assert response.status_code == 200
    confirmed = response.json()
    # The worker starts it, once no run of the task is going.
    assert (confirmed["status"], confirmed["confirmed_by"]) == (
        "awaiting_confirmation",
        "admin@example.com",
    )
    assert confirmed["confirmed_at"] is not None
    assert sender.sent == [("runs.rollback", (shown["id"],))]


async def test_a_plan_that_changed_since_it_was_shown_is_not_confirmed(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    path = f"/api/rollbacks/{planned(postgresql)}"
    shown = (await admin.get(path)).json()
    postgresql.execute(
        "UPDATE management.rollbacks SET plan = jsonb_set(plan, '{complete}', 'false')"
    )
    postgresql.commit()

    response = await admin.post(f"{path}/confirm", json={"plan_digest": shown["plan_digest"]})

    assert (response.status_code, response.json()["code"]) == (409, "plan_changed")
    assert value_of(postgresql, "SELECT confirmed_at FROM management.rollbacks") is None
    assert sender.sent == []


@pytest.mark.parametrize(
    "state",
    [
        {"status": "planning", "plan": None},
        {"status": "running"},
        {"status": "cancelled"},
        {"confirmed_at": datetime(2026, 12, 1, tzinfo=UTC)},
    ],
)
async def test_only_a_plan_that_waits_for_it_can_be_confirmed(
    admin: httpx.AsyncClient,
    postgresql: Connection,
    sender: RecordingSender,
    state: dict[str, Any],
) -> None:
    path = f"/api/rollbacks/{planned(postgresql, **state)}"
    digest = (await admin.get(path)).json()["plan_digest"] or "0"

    response = await admin.post(f"{path}/confirm", json={"plan_digest": digest})

    assert (response.status_code, response.json()["code"]) == (409, "rollback_not_waiting")
    assert sender.sent == []


@pytest.mark.parametrize(
    "state",
    [
        {"status": "planning", "plan": None},
        {},
        {"confirmed_at": datetime(2026, 12, 1, tzinfo=UTC)},
    ],
)
async def test_a_rollback_that_has_not_started_can_be_dropped(
    admin: httpx.AsyncClient, postgresql: Connection, state: dict[str, Any]
) -> None:
    rollback_id = planned(postgresql, **state)

    response = await admin.post(f"/api/rollbacks/{rollback_id}/cancel")

    assert (response.status_code, response.json()["status"]) == (200, "cancelled")
    assert response.json()["finished_at"] is not None


async def test_dropping_a_confirmed_rollback_lets_the_next_run_start(
    admin: httpx.AsyncClient, postgresql: Connection, sender: RecordingSender
) -> None:
    rollback_id = planned(postgresql, confirmed_at=datetime(2026, 12, 1, tzinfo=UTC))

    await admin.post(f"/api/rollbacks/{rollback_id}/cancel")

    task_id = value_of(postgresql, "SELECT id FROM management.tasks")
    assert sender.sent == [("runs.dispatch", (str(task_id),))]


@pytest.mark.parametrize("status", ["running", "completed", "failed", "cancelled"])
async def test_a_rollback_that_has_started_cannot_be_dropped(
    admin: httpx.AsyncClient, postgresql: Connection, status: str
) -> None:
    response = await admin.post(f"/api/rollbacks/{planned(postgresql, status=status)}/cancel")

    assert (response.status_code, response.json()["code"]) == (409, "rollback_started")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", f"/api/runs/{AN_ID}/rollbacks"),
        ("GET", f"/api/rollbacks/{AN_ID}"),
        ("POST", f"/api/rollbacks/{AN_ID}/confirm"),
        ("POST", f"/api/rollbacks/{AN_ID}/cancel"),
    ],
)
async def test_what_does_not_exist_is_not_found(
    admin: httpx.AsyncClient, method: str, path: str
) -> None:
    body = {"plan_digest": "0"} if path.endswith("confirm") else None

    assert (await admin.request(method, path, json=body)).status_code == 404
