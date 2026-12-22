"""Planning and running rollbacks as tasks, and what waits for what (F15.2)."""

import threading
import time
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest

import tasks.heartbeat
from crud.locks import lock_rows
from crud.rollback import apply_rollback
from runtime import Runtime, unit_of_work
from tasks.rollback import plan_run_rollback, run_rollback
from tasks.runs import dispatch_task
from tasks.sweep import sweep
from tests.agent_helpers import WorkerLost, events, run_row, stored
from tests.conftest import RATES_URL, Connection
from tests.crud.test_rollback import Store
from tests.doubles import RecordingSender
from tests.factories import insert_row, insert_run, insert_task
from tests.structure_helpers import create_example_tables

LONG_AGO = "2026-01-01T00:00:00Z"


@pytest.fixture
def store(runtime: Runtime, postgresql: Connection) -> Store:
    """The example tables with the currency USD, made by an earlier run."""
    store = Store(runtime, postgresql)
    earlier = store.run("Earlier")
    create_example_tables(runtime, earlier)
    return store.insert(earlier, "currencies", {"code": "USD"})


@pytest.fixture
def task(postgresql: Connection) -> UUID:
    return insert_task(postgresql, name="CBK rates", source_url=RATES_URL)


@pytest.fixture
def run(store: Store, postgresql: Connection, task: UUID) -> UUID:
    """A finished run that stored the currency EUR."""
    run = insert_run(postgresql, task, status="completed")
    store.insert(run, "currencies", {"code": "EUR"})
    return run


def _request(postgresql: Connection, run: UUID, **values: Any) -> UUID:
    """Ask for a rollback, as the service does."""
    return insert_row(postgresql, "rollbacks", {"run_id": run} | values)


def _confirm(postgresql: Connection, rollback: UUID) -> None:
    """Confirm a rollback, as the service does."""
    _set(postgresql, "rollbacks", rollback, "confirmed_at = now()")


def _planned(runtime: Runtime, postgresql: Connection, run: UUID) -> UUID:
    """A rollback that is planned and confirmed."""
    rollback = _request(postgresql, run)
    assert plan_run_rollback(runtime, rollback) is True
    _confirm(postgresql, rollback)
    return rollback


def _set(postgresql: Connection, table: str, id: UUID, assignment: str) -> None:
    postgresql.execute(f"UPDATE management.{table} SET {assignment} WHERE id = %s", [id])
    postgresql.commit()


def _rollback(postgresql: Connection, id: UUID) -> dict[str, Any]:
    columns = ("status::text", "plan", "error", "confirmed_at", "started_at", "finished_at")
    row = postgresql.execute(
        f"SELECT {', '.join(columns)} FROM management.rollbacks WHERE id = %s", [id]
    ).fetchone()
    postgresql.commit()
    assert row is not None
    return dict(zip(("status", *columns[1:]), row, strict=True))


def _currencies(postgresql: Connection) -> list[str]:
    return [row[0] for row in stored(postgresql, "currencies", "code, _row_id")]


# --- Planning ------------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["completed", "failed", "cancelled"])
def test_a_finished_run_gets_a_plan_that_waits_for_confirmation(
    postgresql: Connection, runtime: Runtime, run: UUID, status: str
) -> None:
    _set(postgresql, "runs", run, f"status = '{status}'")
    rollback = _request(postgresql, run)

    assert plan_run_rollback(runtime, rollback) is True

    row = _rollback(postgresql, rollback)
    assert row["status"] == "awaiting_confirmation"
    assert row["plan"] == {
        "complete": True,
        "reverts": [{"change": "insert_rows", "table": "Currencies", "column": None, "count": 1}],
        "blocked": [],
        "warnings": [],
    }
    assert events(postgresql, run, "rollback") == [
        (
            "rollback",
            {
                "rollback_id": str(rollback),
                "status": "awaiting_confirmation",
                "plan": row["plan"],
            },
        )
    ]
    assert _currencies(postgresql) == ["EUR", "USD"]


@pytest.mark.parametrize("status", ["queued", "running", "awaiting_approval", "rolled_back"])
def test_a_run_that_is_not_finished_or_already_undone_cannot_be_planned(
    postgresql: Connection, runtime: Runtime, run: UUID, status: str
) -> None:
    _set(postgresql, "runs", run, f"status = '{status}'")
    rollback = _request(postgresql, run)

    plan_run_rollback(runtime, rollback)

    row = _rollback(postgresql, rollback)
    assert row["status"] == "failed"
    assert "can be rolled back" in row["error"]


def test_a_duplicate_message_does_not_plan_again(
    postgresql: Connection, runtime: Runtime, run: UUID
) -> None:
    rollback = _planned(runtime, postgresql, run)

    assert plan_run_rollback(runtime, rollback) is False
    assert _rollback(postgresql, rollback)["confirmed_at"] is not None


def test_an_unexpected_error_while_planning_fails_the_rollback_and_is_raised(
    postgresql: Connection, runtime: Runtime, run: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _break(*_: object) -> None:
        raise ZeroDivisionError

    rollback = _request(postgresql, run)
    monkeypatch.setattr("tasks.rollback.plan_rollback", _break)

    with pytest.raises(ZeroDivisionError):
        plan_run_rollback(runtime, rollback)

    assert _rollback(postgresql, rollback)["status"] == "failed"


# --- Running -------------------------------------------------------------------------------


def test_a_confirmed_rollback_undoes_the_run_and_is_written_to_its_log(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender, run: UUID, task: UUID
) -> None:
    rollback = _planned(runtime, postgresql, run)

    assert run_rollback(runtime, rollback) is True

    assert _currencies(postgresql) == ["USD"]
    row = _rollback(postgresql, rollback)
    assert (row["status"], row["error"]) == ("completed", None)
    assert row["started_at"] is not None
    assert row["finished_at"] is not None
    assert run_row(postgresql, run)["status"] == "rolled_back"
    logged = [e for e in events(postgresql, run) if e[0] in ("rollback", "status")]
    assert [e[1]["status"] for e in logged] == [
        "awaiting_confirmation",
        "running",
        "completed",
        "rolled_back",
    ]
    assert logged[-1][0] == "status"
    assert sender.sent[-1] == ("runs.dispatch", (str(task),))
    assert run_rollback(runtime, rollback) is False


@pytest.mark.parametrize("status", ["planning", "awaiting_confirmation", "cancelled"])
def test_a_rollback_that_is_not_confirmed_does_not_run(
    postgresql: Connection, runtime: Runtime, run: UUID, status: str
) -> None:
    rollback = _request(postgresql, run, status=status)

    assert run_rollback(runtime, rollback) is False

    assert _currencies(postgresql) == ["EUR", "USD"]


def test_a_partly_blocked_run_keeps_its_status_until_the_rest_is_undone(
    postgresql: Connection, runtime: Runtime, store: Store, run: UUID
) -> None:
    store.insert(run, "currencies", {"code": "GBP"})
    later = store.run("Later")
    rate = {"currency": "EUR", "observation_date": "2026-12-14", "kes_per_unit": 151}
    store.insert(later, "exchange_rates", rate)

    first = _planned(runtime, postgresql, run)
    run_rollback(runtime, first)

    assert _currencies(postgresql) == ["EUR", "USD"]
    assert _rollback(postgresql, first)["status"] == "completed"
    assert _rollback(postgresql, first)["plan"]["blocked"][0]["run_id"] == str(later)
    assert run_row(postgresql, run)["status"] == "completed"

    run_rollback(runtime, _planned(runtime, postgresql, later))
    run_rollback(runtime, _planned(runtime, postgresql, run))

    assert _currencies(postgresql) == ["USD"]
    assert run_row(postgresql, run)["status"] == "rolled_back"


def test_a_plan_that_went_stale_must_be_confirmed_again(
    postgresql: Connection, runtime: Runtime, store: Store, sender: RecordingSender, run: UUID
) -> None:
    rollback = _planned(runtime, postgresql, run)
    rate = {"currency": "EUR", "observation_date": "2026-12-14", "kes_per_unit": 151}
    store.insert(store.run("Later"), "exchange_rates", rate)

    run_rollback(runtime, rollback)

    row = _rollback(postgresql, rollback)
    assert (row["status"], row["confirmed_at"], row["started_at"]) == (
        "awaiting_confirmation",
        None,
        None,
    )
    assert row["plan"]["complete"] is False
    assert events(postgresql, run, "rollback")[-1][1]["plan"] == row["plan"]
    assert _currencies(postgresql) == ["EUR", "USD"]
    assert sender.sent[-1][0] == "runs.dispatch"

    _confirm(postgresql, rollback)
    run_rollback(runtime, rollback)

    assert _rollback(postgresql, rollback)["status"] == "completed"


def test_a_step_that_fails_changes_nothing_and_fails_the_rollback_with_the_reason(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender, run: UUID
) -> None:
    postgresql.execute(
        "CREATE FUNCTION data.refuse() RETURNS trigger LANGUAGE plpgsql "
        "AS $$ BEGIN RAISE EXCEPTION 'not today'; END $$"
    )
    postgresql.execute(
        "CREATE TRIGGER refuse BEFORE DELETE ON data.currencies EXECUTE FUNCTION data.refuse()"
    )
    postgresql.commit()
    rollback = _planned(runtime, postgresql, run)

    run_rollback(runtime, rollback)

    row = _rollback(postgresql, rollback)
    assert row["status"] == "failed"
    assert "not today" in row["error"]
    assert events(postgresql, run, "rollback")[-1][1]["reason"] == row["error"]
    assert run_row(postgresql, run)["status"] == "completed"
    assert _currencies(postgresql) == ["EUR", "USD"]
    assert sender.sent[-1][0] == "runs.dispatch"


def test_an_unexpected_error_fails_the_rollback_and_is_raised(
    postgresql: Connection, runtime: Runtime, run: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _break(*_: object) -> None:
        raise ZeroDivisionError

    rollback = _planned(runtime, postgresql, run)
    monkeypatch.setattr("tasks.rollback.apply_rollback", _break)

    with pytest.raises(ZeroDivisionError):
        run_rollback(runtime, rollback)

    row = _rollback(postgresql, rollback)
    assert row["status"] == "failed"
    assert "unexpected error" in row["error"]


def test_a_table_that_is_busy_for_a_moment_only_delays_the_rollback(
    postgresql: Connection,
    runtime: Runtime,
    run: UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tasks.rollback.DDL_LOCK_TIMEOUT_MS", 50)
    monkeypatch.setattr("tasks.rollback.DDL_RETRY_BACKOFF_SECONDS", 0.2)
    rollback = _planned(runtime, postgresql, run)
    postgresql.execute("LOCK TABLE data.currencies IN SHARE MODE")
    timer = threading.Timer(0.3, postgresql.rollback)
    timer.start()

    run_rollback(runtime, rollback)
    timer.join()

    assert _rollback(postgresql, rollback)["status"] == "completed"


def test_a_table_that_stays_busy_fails_the_rollback(
    postgresql: Connection, runtime: Runtime, run: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tasks.rollback.DDL_LOCK_TIMEOUT_MS", 20)
    monkeypatch.setattr("tasks.rollback.DDL_RETRY_BACKOFF_SECONDS", 0.01)
    rollback = _planned(runtime, postgresql, run)
    postgresql.execute("LOCK TABLE data.currencies IN SHARE MODE")

    run_rollback(runtime, rollback)
    postgresql.rollback()

    row = _rollback(postgresql, rollback)
    assert row["status"] == "failed"
    assert "busy" in row["error"]
    assert _currencies(postgresql) == ["EUR", "USD"]


# --- Waiting for each other ----------------------------------------------------------------


@pytest.mark.parametrize(
    "active",
    [
        {"status": "running"},
        {"status": "awaiting_approval"},
        {"status": "queued", "dispatched_at": LONG_AGO},
    ],
)
def test_a_rollback_waits_while_a_run_of_its_task_is_active(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    run: UUID,
    task: UUID,
    active: dict[str, Any],
) -> None:
    rollback = _planned(runtime, postgresql, run)
    other = insert_run(postgresql, task, **active)

    assert run_rollback(runtime, rollback) is False
    assert _rollback(postgresql, rollback)["status"] == "awaiting_confirmation"

    _set(postgresql, "runs", other, "status = 'completed'")
    dispatch_task(runtime, task)

    assert sender.sent[-1] == ("runs.rollback", (str(rollback),))
    assert run_rollback(runtime, rollback) is True


def test_a_confirmed_rollback_goes_before_the_next_queued_run(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender, run: UUID, task: UUID
) -> None:
    rollback = _planned(runtime, postgresql, run)
    queued = insert_run(postgresql, task)

    assert dispatch_task(runtime, task) is None
    assert sender.sent[-1] == ("runs.rollback", (str(rollback),))

    run_rollback(runtime, rollback)

    assert dispatch_task(runtime, task) == queued


def test_a_running_rollback_counts_as_an_active_run_of_its_task(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender, run: UUID, task: UUID
) -> None:
    waiting = _planned(runtime, postgresql, run)
    _request(postgresql, run, status="running", heartbeat_at="2100-01-01T00:00:00Z")
    insert_run(postgresql, task)

    assert dispatch_task(runtime, task) is None
    assert run_rollback(runtime, waiting) is False
    assert sender.sent == []


def test_a_rollback_of_another_task_does_not_hold_up_a_run(
    postgresql: Connection, runtime: Runtime, run: UUID
) -> None:
    _request(postgresql, run, status="running")
    other_task = insert_task(postgresql, name="Another")
    queued = insert_run(postgresql, other_task)

    assert dispatch_task(runtime, other_task) == queued


# --- Heartbeats, lost workers and lost messages --------------------------------------------


def _during_the_rollback(monkeypatch: pytest.MonkeyPatch, do: Callable[[], None]) -> None:
    def _apply(*args: Any) -> None:
        do()
        apply_rollback(*args)

    monkeypatch.setattr("tasks.rollback.apply_rollback", _apply)


def test_a_rollback_sends_heartbeats_while_it_works(
    postgresql: Connection, runtime: Runtime, run: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tasks.heartbeat, "HEARTBEAT_SECONDS", 0.02)
    rollback = _planned(runtime, postgresql, run)
    beats = set()

    def _watch() -> None:
        for _ in range(5):
            time.sleep(0.05)
            beats.add(
                postgresql.execute(
                    "SELECT heartbeat_at FROM management.rollbacks WHERE id = %s", [rollback]
                ).fetchone()
            )
            postgresql.commit()

    _during_the_rollback(monkeypatch, _watch)
    run_rollback(runtime, rollback)

    assert len(beats) >= 3


def test_a_rollback_whose_worker_was_lost_fails_with_nothing_changed(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    run: UUID,
    task: UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _lost() -> None:
        raise WorkerLost

    rollback = _planned(runtime, postgresql, run)
    _during_the_rollback(monkeypatch, _lost)
    with pytest.raises(WorkerLost):
        run_rollback(runtime, rollback)
    sweep(runtime)
    assert _rollback(postgresql, rollback)["status"] == "running"
    _set(postgresql, "rollbacks", rollback, "heartbeat_at = now() - interval '6 minutes'")

    sweep(runtime)

    row = _rollback(postgresql, rollback)
    assert row["status"] == "failed"
    assert "nothing was changed" in row["error"]
    assert _currencies(postgresql) == ["EUR", "USD"]
    assert ("runs.dispatch", (str(task),)) in sender.sent


def test_a_worker_that_comes_back_after_its_rollback_was_failed_changes_nothing(
    postgresql: Connection, runtime: Runtime, run: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    rollback = _planned(runtime, postgresql, run)
    _during_the_rollback(
        monkeypatch,
        lambda: _set(postgresql, "rollbacks", rollback, "status = 'failed', error = 'lost'"),
    )

    run_rollback(runtime, rollback)

    assert _rollback(postgresql, rollback)["error"] == "lost"
    assert _currencies(postgresql) == ["EUR", "USD"]
    assert run_row(postgresql, run)["status"] == "completed"


def test_rollback_messages_that_were_lost_are_sent_again(
    postgresql: Connection, runtime: Runtime, store: Store, sender: RecordingSender, run: UUID
) -> None:
    planning = _request(postgresql, run, requested_at=LONG_AGO)
    _request(postgresql, run)  # asked for just now
    confirmed = _request(
        postgresql, store.run("B"), status="awaiting_confirmation", confirmed_at=LONG_AGO
    )
    _request(postgresql, store.run("C"), status="awaiting_confirmation", requested_at=LONG_AGO)
    busy = insert_task(postgresql, name="Busy")
    insert_run(postgresql, busy, status="awaiting_approval")
    waiting = insert_run(postgresql, busy, status="completed")
    _request(postgresql, waiting, status="awaiting_confirmation", confirmed_at=LONG_AGO)
    sender.sent.clear()

    sweep(runtime)

    rollbacks = [message for message in sender.sent if "rollback" in message[0]]
    assert sorted(rollbacks) == [
        ("runs.plan_rollback", (str(planning),)),
        ("runs.rollback", (str(confirmed),)),
    ]


def test_planning_waits_for_changes_in_progress(
    postgresql: Connection, runtime: Runtime, run: UUID
) -> None:
    """A plan made while another run writes would describe a state that never was."""
    rollback = _request(postgresql, run)
    with unit_of_work(runtime) as work:
        lock_rows(work.connection)
        thread = threading.Thread(target=plan_run_rollback, args=(runtime, rollback))
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
    thread.join()

    assert _rollback(postgresql, rollback)["status"] == "awaiting_confirmation"
