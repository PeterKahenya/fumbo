"""Cancelling a run and failing one (F14.1, F14.2)."""

import pytest
from celery.exceptions import SoftTimeLimitExceeded

import tasks.runs
from runtime import Runtime
from tasks.runs import RUN_TIME_LIMIT_SECONDS, execute_run, resume_run
from tests.agent_helpers import (
    USD_14,
    USD_15,
    acting,
    call,
    dispatched_run,
    events,
    lose_worker,
    operations_of,
    play,
    playing,
    request_cancel,
    run_row,
    stored,
    turn,
    with_tables,
)
from tests.conftest import Connection
from tests.doubles import RecordingSender
from tests.factories import insert_task, insert_user
from tests.structure_helpers import CURRENCIES_TABLE

DONE = turn(says="Done.")


def test_a_running_run_stops_before_its_next_step_and_keeps_what_it_did(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    task = insert_task(postgresql)
    with_tables(runtime, postgresql, task)
    run_id = dispatched_run(postgresql, task)
    insert_14 = call("insert_rows", table="exchange_rates", rows=[USD_14], source_section=1)
    insert_15 = call("insert_rows", table="exchange_rates", rows=[USD_15], source_section=1)
    cancelled = acting(
        runtime, {1: lambda: request_cancel(postgresql, run_id)}, turn(insert_14), turn(insert_15)
    )

    execute_run(cancelled, run_id)

    row = run_row(postgresql, run_id)
    assert row["status"] == "cancelled"
    assert row["summary"]["tables"][0]["inserted"] == 1
    assert len(stored(postgresql, "exchange_rates", "currency, kes_per_unit")) == 1
    assert events(postgresql, run_id)[-1] == ("status", {"status": "cancelled"})
    assert sender.sent[-1] == ("runs.dispatch", (str(task),))


def test_a_run_cancelled_while_it_waits_ends_without_calling_the_model(
    postgresql: Connection, runtime: Runtime
) -> None:
    create = call("create_table", operation=CURRENCIES_TABLE, reason="New data.", source_section=1)
    run_id = play(runtime, postgresql, insert_task(postgresql), turn(create))
    request_cancel(postgresql, run_id)

    assert resume_run(acting(runtime, {1: lose_worker}, turn(create), DONE), run_id) is True

    row = run_row(postgresql, run_id)
    assert row["status"] == "cancelled"
    assert [d["status"] for d in row["summary"]["declined"]] == ["cancelled"]


def test_a_run_cancelled_as_it_asks_for_approval_does_not_wait(
    postgresql: Connection, runtime: Runtime
) -> None:
    create = call("create_table", operation=CURRENCIES_TABLE, reason="New data.", source_section=1)
    run_id = dispatched_run(postgresql, insert_task(postgresql))
    cancelled = acting(runtime, {0: lambda: request_cancel(postgresql, run_id)}, turn(create))

    execute_run(cancelled, run_id)

    assert run_row(postgresql, run_id)["status"] == "cancelled"
    assert [o["status"] for o in operations_of(postgresql, run_id)] == ["cancelled"]


def test_a_failed_run_keeps_its_changes_notifies_admins_and_dispatches_the_next(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    insert_user(postgresql, "ada@example.com", "admin")
    task = insert_task(postgresql, name="CBK rates")
    with_tables(runtime, postgresql, task)
    run_id = dispatched_run(postgresql, task)
    insert_14 = call("insert_rows", table="exchange_rates", rows=[USD_14], source_section=1)

    with pytest.raises(RuntimeError):
        execute_run(playing(runtime, turn(insert_14)), run_id)

    row = run_row(postgresql, run_id)
    assert row["status"] == "failed"
    assert row["summary"]["tables"][0]["inserted"] == 1
    notified = postgresql.execute(
        "SELECT kind::text, title, body FROM management.notifications WHERE run_id = %s", [run_id]
    ).fetchall()
    [(kind, title, body)] = notified
    assert kind == "run_failed"
    assert title.startswith("CBK rates #")
    assert body == row["error"]
    assert ("runs.dispatch", (str(task),)) in sender.sent


def test_a_run_that_reaches_the_time_limit_fails_and_says_so(
    postgresql: Connection, runtime: Runtime
) -> None:
    def _time_out() -> None:
        raise SoftTimeLimitExceeded

    run_id = dispatched_run(postgresql, insert_task(postgresql))

    execute_run(acting(runtime, {0: _time_out}, DONE), run_id)

    row = run_row(postgresql, run_id)
    assert (row["status"], row["error"]) == (
        "failed",
        "The run reached its 2-hour limit before it finished.",
    )


def test_celery_enforces_the_time_limit_on_every_task_that_runs_the_agent() -> None:
    assert RUN_TIME_LIMIT_SECONDS == 2 * 60 * 60
    for task in (tasks.runs.execute, tasks.runs.resume, tasks.runs.recover):
        assert task.soft_time_limit == RUN_TIME_LIMIT_SECONDS
