"""Dispatching and executing runs: one active run per task (§5.3, plan F5.2)."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import pytest

from runtime import Runtime
from tasks.runs import dispatch_task, execute_run
from tests.conftest import Connection
from tests.doubles import RecordingSender
from tests.factories import insert_run, insert_task


def _status(postgresql: Connection, run_id: UUID) -> tuple[object, ...]:
    row = postgresql.execute(
        "SELECT status, dispatched_at IS NOT NULL, started_at IS NOT NULL, "
        "finished_at IS NOT NULL FROM management.runs WHERE id = %s",
        [run_id],
    ).fetchone()
    assert row is not None
    return tuple(row)


# --- Dispatch ------------------------------------------------------------------------------


def test_dispatch_marks_the_oldest_queued_run_and_sends_it_to_execute(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    task_id = insert_task(postgresql)
    oldest = insert_run(postgresql, task_id, queued_at="2026-12-18T10:00:00Z")
    newer = insert_run(postgresql, task_id, queued_at="2026-12-18T11:00:00Z")

    dispatched = dispatch_task(runtime, task_id)

    assert dispatched == oldest
    assert sender.sent == [("runs.execute", (str(oldest),))]
    assert _status(postgresql, oldest) == ("queued", True, False, False)
    assert _status(postgresql, newer) == ("queued", False, False, False)


@pytest.mark.parametrize(
    "active",
    [
        {"status": "running", "started_at": "2026-12-18T09:00:00Z"},
        {"status": "awaiting_approval"},
        {"status": "queued", "dispatched_at": "2026-12-18T09:00:00Z"},
    ],
    ids=["running", "awaiting approval", "queued and dispatched"],
)
def test_dispatch_sends_nothing_while_another_run_of_the_task_is_active(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    active: dict[str, str],
) -> None:
    task_id = insert_task(postgresql)
    insert_run(postgresql, task_id, queued_at="2026-12-18T08:00:00Z", **active)
    waiting = insert_run(postgresql, task_id)

    assert dispatch_task(runtime, task_id) is None

    assert sender.sent == []
    assert _status(postgresql, waiting) == ("queued", False, False, False)


def test_dispatch_with_no_queued_run_does_nothing(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    task_id = insert_task(postgresql)
    insert_run(postgresql, task_id, status="completed")

    assert dispatch_task(runtime, task_id) is None
    assert sender.sent == []


def test_runs_of_other_tasks_do_not_hold_up_dispatch(
    postgresql: Connection, runtime: Runtime
) -> None:
    other = insert_task(postgresql)
    insert_run(postgresql, other, status="running")
    task_id = insert_task(postgresql)
    run_id = insert_run(postgresql, task_id)

    assert dispatch_task(runtime, task_id) == run_id


def test_two_dispatches_at_the_same_moment_send_one_run(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    task_id = insert_task(postgresql)
    insert_run(postgresql, task_id)
    insert_run(postgresql, task_id)
    barrier = Barrier(2)

    def dispatch() -> UUID | None:
        barrier.wait()
        return dispatch_task(runtime, task_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: dispatch(), range(2)))

    assert sum(result is not None for result in results) == 1
    assert len(sender.sent) == 1


# --- Execute -------------------------------------------------------------------------------


def test_a_dispatched_run_goes_from_running_to_completed(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = insert_task(postgresql)
    run_id = insert_run(postgresql, task_id, dispatched_at="2026-12-18T10:00:00Z")

    assert execute_run(runtime, run_id) is True

    assert _status(postgresql, run_id) == ("completed", True, True, True)


def test_executing_a_run_logs_its_status_changes_in_order(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = insert_task(postgresql)
    run_id = insert_run(postgresql, task_id, dispatched_at="2026-12-18T10:00:00Z")

    execute_run(runtime, run_id)

    events = postgresql.execute(
        "SELECT seq, type, payload FROM management.run_events WHERE run_id = %s ORDER BY seq",
        [run_id],
    ).fetchall()
    assert events == [
        (1, "status", {"status": "running"}),
        (2, "status", {"status": "completed"}),
    ]


def test_a_finished_run_dispatches_its_task_again(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    task_id = insert_task(postgresql)
    run_id = insert_run(postgresql, task_id, dispatched_at="2026-12-18T10:00:00Z")

    execute_run(runtime, run_id)

    assert sender.sent == [("runs.dispatch", (str(task_id),))]


def test_the_next_queued_run_starts_once_the_active_one_finishes(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    task_id = insert_task(postgresql)
    first = insert_run(postgresql, task_id, queued_at="2026-12-18T10:00:00Z")
    second = insert_run(postgresql, task_id, queued_at="2026-12-18T10:01:00Z")
    dispatch_task(runtime, task_id)
    assert dispatch_task(runtime, task_id) is None

    execute_run(runtime, first)

    assert dispatch_task(runtime, task_id) == second


@pytest.mark.parametrize(
    "state",
    [
        {"status": "queued"},
        {"status": "running", "dispatched_at": "2026-12-18T10:00:00Z"},
        {"status": "completed", "dispatched_at": "2026-12-18T10:00:00Z"},
        {"status": "cancelled", "dispatched_at": "2026-12-18T10:00:00Z"},
    ],
    ids=["not dispatched", "already running", "completed", "cancelled"],
)
def test_execute_does_nothing_for_a_run_that_is_not_queued_and_dispatched(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    state: dict[str, str],
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), **state)
    before = _status(postgresql, run_id)

    assert execute_run(runtime, run_id) is False

    assert _status(postgresql, run_id) == before
    assert sender.sent == []


def test_a_redelivered_execute_never_runs_a_run_twice(
    postgresql: Connection, runtime: Runtime
) -> None:
    run_id = insert_run(postgresql, insert_task(postgresql), dispatched_at="2026-12-18T10:00:00Z")

    assert execute_run(runtime, run_id) is True
    assert execute_run(runtime, run_id) is False

    count = postgresql.execute(
        "SELECT count(*) FROM management.run_events WHERE run_id = %s", [run_id]
    ).fetchone()
    assert count == (2,)
