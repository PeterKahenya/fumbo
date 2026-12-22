"""Heartbeats, lost workers, lost messages, shutdown and pruning (F14.3)."""

import time
from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest

import shutdown
import tasks.heartbeat
from runtime import Runtime
from sources.fetch import FetchedPage
from tasks.maintenance import prune_checkpoints
from tasks.runs import execute_run, recover_run
from tasks.sweep import sweep
from tests.agent_helpers import (
    USD_14,
    USD_15,
    WorkerLost,
    acting,
    call,
    dispatched_run,
    events,
    lose_worker,
    play,
    playing,
    request_cancel,
    run_row,
    stored,
    turn,
    with_tables,
)
from tests.conftest import RATES_URL, Connection
from tests.doubles import FakeFetcher, RecordingSender
from tests.factories import insert_row, insert_run, insert_task, insert_user
from tests.structure_helpers import CURRENCIES_TABLE

DONE = turn(says="Done.")
LONG_AGO = "2026-01-01T00:00:00Z"


def _insert_turn(row: dict[str, Any]) -> Any:
    return turn(call("insert_rows", table="exchange_rates", rows=[row], source_section=1))


def _set(postgresql: Connection, run_id: UUID, assignment: str) -> None:
    postgresql.execute(f"UPDATE management.runs SET {assignment} WHERE id = %s", [run_id])
    postgresql.commit()


def _lost_run(runtime: Runtime, postgresql: Connection, task: UUID, *turns: Any) -> UUID:
    """A run whose worker was killed while the model answered its second turn."""
    run_id = dispatched_run(postgresql, task)
    with pytest.raises(WorkerLost):
        execute_run(acting(runtime, {1: lose_worker}, *turns), run_id)
    assert run_row(postgresql, run_id)["status"] == "running"
    _set(postgresql, run_id, "heartbeat_at = now() - interval '6 minutes'")
    return run_id


def _recoveries(postgresql: Connection, run_id: UUID) -> int:
    row = postgresql.execute(
        "SELECT recoveries FROM management.runs WHERE id = %s", [run_id]
    ).fetchone()
    postgresql.commit()
    assert row is not None
    return int(row[0])


# --- Heartbeats ----------------------------------------------------------------------------


def test_a_heartbeat_is_sent_even_during_a_slow_step(
    postgresql: Connection, runtime: Runtime, fetcher: FakeFetcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tasks.heartbeat, "HEARTBEAT_SECONDS", 0.02)
    run_id = dispatched_run(postgresql, insert_task(postgresql))
    beats = set()

    class SlowFetcher:
        def fetch(self, url: str) -> FetchedPage:
            for _ in range(5):
                time.sleep(0.05)
                row = postgresql.execute(
                    "SELECT heartbeat_at FROM management.runs WHERE id = %s", [run_id]
                ).fetchone()
                postgresql.commit()
                beats.add(row)
            return fetcher.fetch(url)

    execute_run(replace(playing(runtime, DONE), fetcher=SlowFetcher()), run_id)

    assert len(beats) >= 3


# --- Lost workers --------------------------------------------------------------------------


def test_a_run_whose_worker_is_lost_carries_on_once_from_its_last_step(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender, fetcher: FakeFetcher
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    turns = [_insert_turn(USD_14), _insert_turn(USD_15), DONE]
    run_id = _lost_run(runtime, postgresql, task, *turns)
    fetcher.serve(RATES_URL, "a page,that changed\n1,2\n")

    sweep(runtime)

    assert _recoveries(postgresql, run_id) == 1
    assert ("runs.recover", (str(run_id),)) in sender.sent
    assert recover_run(playing(runtime, *turns), run_id) is True
    assert run_row(postgresql, run_id)["status"] == "completed"
    assert len(stored(postgresql, "exchange_rates", "currency, observation_date")) == 2
    assert len(events(postgresql, run_id, "values")) == 2
    assert recover_run(playing(runtime, *turns), run_id) is False


def test_a_second_lost_worker_fails_the_run(postgresql: Connection, runtime: Runtime) -> None:
    run_id = _lost_run(
        runtime, postgresql, insert_task(postgresql), turn(call("read_source", section=1)), DONE
    )
    _set(postgresql, run_id, "recoveries = 1")

    sweep(runtime)

    row = run_row(postgresql, run_id)
    assert row["status"] == "failed"
    assert "stopped twice" in row["error"]


def test_a_lost_run_with_a_cancel_request_ends_as_cancelled(
    postgresql: Connection, runtime: Runtime
) -> None:
    run_id = _lost_run(
        runtime, postgresql, insert_task(postgresql), turn(call("read_source", section=1)), DONE
    )
    request_cancel(postgresql, run_id)

    sweep(runtime)

    assert run_row(postgresql, run_id)["status"] == "cancelled"


def test_a_worker_that_comes_back_leaves_a_recovered_run_alone(
    postgresql: Connection, runtime: Runtime
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    run_id = dispatched_run(postgresql, task)

    def _frozen_too_long() -> None:
        _set(postgresql, run_id, "recoveries = 1")

    execute_run(acting(runtime, {0: _frozen_too_long}, _insert_turn(USD_14), DONE), run_id)

    assert run_row(postgresql, run_id)["status"] == "running"
    assert stored(postgresql, "exchange_rates", "currency, observation_date") == []


def test_a_worker_lost_after_the_last_step_only_has_to_finish_the_run(
    postgresql: Connection, runtime: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _lost(*_: object, **__: object) -> None:
        raise WorkerLost

    run_id = dispatched_run(postgresql, insert_task(postgresql))
    with monkeypatch.context() as patch:
        patch.setattr("tasks.runs.finish_run", _lost)
        with pytest.raises(WorkerLost):
            execute_run(playing(runtime, DONE), run_id)
    _set(postgresql, run_id, "heartbeat_at = NULL")

    recover_run(playing(runtime), run_id)

    assert run_row(postgresql, run_id)["status"] == "completed"
    assert len(events(postgresql, run_id, "message")) == 1


def test_a_healthy_run_is_left_alone(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    run_id = insert_run(
        postgresql,
        insert_task(postgresql),
        status="running",
        dispatched_at=LONG_AGO,
        started_at=LONG_AGO,
    )
    _set(postgresql, run_id, "heartbeat_at = now() - interval '1 minute'")

    sweep(runtime)

    assert run_row(postgresql, run_id)["status"] == "running"
    assert sender.sent == []


# --- Lost messages -------------------------------------------------------------------------


def test_messages_that_were_lost_are_sent_again(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    waiting, dispatched = insert_task(postgresql), insert_task(postgresql)
    insert_run(postgresql, waiting, queued_at=LONG_AGO)
    stuck = insert_run(postgresql, dispatched, queued_at=LONG_AGO, dispatched_at=LONG_AGO)
    insert_run(postgresql, dispatched, queued_at=LONG_AGO)  # waits its turn
    decided = insert_run(
        postgresql, insert_task(postgresql), status="awaiting_approval", dispatched_at=LONG_AGO
    )
    insert_row(
        postgresql,
        "approvals",
        {
            "run_id": decided,
            "interrupt": "{}",
            "status": "decided",
            "expires_at": LONG_AGO,
            "resolved_at": LONG_AGO,
        },
    )
    undecided = insert_run(
        postgresql, insert_task(postgresql), status="awaiting_approval", dispatched_at=LONG_AGO
    )
    insert_row(
        postgresql,
        "approvals",
        {"run_id": undecided, "interrupt": "{}", "expires_at": "2100-01-01T00:00:00Z"},
    )

    sweep(runtime)

    assert sorted(sender.sent) == sorted(
        [
            ("runs.dispatch", (str(waiting),)),
            ("runs.execute", (str(stuck),)),
            ("runs.resume", (str(decided),)),
        ]
    )


def test_a_message_sent_again_is_given_time_to_arrive(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    insert_run(postgresql, insert_task(postgresql), queued_at=LONG_AGO, dispatched_at=LONG_AGO)

    sweep(runtime)
    sweep(runtime)

    assert len(sender.sent) == 1


@pytest.mark.parametrize(
    ("age", "values", "sent"),
    [
        ("6 minutes", {}, True),
        ("1 minute", {}, False),
        ("2 days", {}, False),
        ("6 minutes", {"email_wanted": False}, False),
        ("6 minutes", {"emailed_at": LONG_AGO}, False),
    ],
)
def test_emails_that_never_went_out_are_sent_again(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    age: str,
    values: dict[str, Any],
    sent: bool,
) -> None:
    user = insert_user(postgresql, "ada@example.com", "admin")
    notification = insert_row(
        postgresql,
        "notifications",
        {"user_id": user, "kind": "run_failed", "title": "It failed", "email_wanted": True}
        | values,
    )
    postgresql.execute(
        "UPDATE management.notifications SET created_at = now() - %s::interval", [age]
    )
    postgresql.commit()

    sweep(runtime)

    assert sender.sent == ([("notify.email", (str(notification),))] if sent else [])


# --- Shutting down -------------------------------------------------------------------------


def test_a_worker_told_to_stop_hands_its_run_over_after_the_current_step(
    postgresql: Connection,
    runtime: Runtime,
    sender: RecordingSender,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    turns = [_insert_turn(USD_14), _insert_turn(USD_15), DONE]
    run_id = dispatched_run(postgresql, task)
    with monkeypatch.context() as patch:
        stopping = {1: lambda: patch.setattr(shutdown, "is_stopping", lambda: True)}
        execute_run(acting(runtime, stopping, *turns), run_id)

    assert run_row(postgresql, run_id)["status"] == "running"
    assert len(stored(postgresql, "exchange_rates", "currency, observation_date")) == 1
    assert sender.sent[-1] == ("runs.recover", (str(run_id),))

    assert recover_run(playing(runtime, *turns), run_id) is True
    assert run_row(postgresql, run_id)["status"] == "completed"
    assert _recoveries(postgresql, run_id) == 0
    assert len(stored(postgresql, "exchange_rates", "currency, observation_date")) == 2


def test_a_run_handed_over_whose_message_was_lost_is_sent_again(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    run_id = insert_run(
        postgresql, insert_task(postgresql), status="running", dispatched_at=LONG_AGO
    )

    sweep(runtime)

    assert sender.sent == [("runs.recover", (str(run_id),))]


def test_the_stop_signal_is_seen_by_forked_workers() -> None:
    import os

    try:
        shutdown.request_stop()
        child = os.fork()
        if child == 0:
            os._exit(0 if shutdown.is_stopping() else 1)
        assert os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]) == 0
    finally:
        shutdown.clear()
    assert shutdown.is_stopping() is False


# --- Pruning -------------------------------------------------------------------------------


def test_only_checkpoints_of_runs_long_finished_are_pruned(
    postgresql: Connection, runtime: Runtime
) -> None:
    old = play(runtime, postgresql, insert_task(postgresql), DONE)
    recent = play(runtime, postgresql, insert_task(postgresql), DONE)
    create = call("create_table", operation=CURRENCIES_TABLE, reason="New data.", source_section=1)
    waiting = play(runtime, postgresql, insert_task(postgresql), turn(create))
    _set(postgresql, old, "finished_at = now() - interval '31 days'")
    _set(postgresql, recent, "finished_at = now() - interval '29 days'")
    logged = events(postgresql, old)

    assert prune_checkpoints(runtime) == 1

    left = postgresql.execute("SELECT DISTINCT thread_id FROM langgraph.checkpoints").fetchall()
    postgresql.commit()
    assert {row[0] for row in left} == {str(recent), str(waiting)}
    assert events(postgresql, old) == logged
    assert run_row(postgresql, old)["summary"] is not None
