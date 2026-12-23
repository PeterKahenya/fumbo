"""Starting recurring tasks on their schedule (architecture §5.3, plan F6.1)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import UUID

import time_machine

from runtime import Runtime
from tasks.schedule import tick_schedule
from tests.conftest import Connection
from tests.doubles import RecordingSender
from tests.factories import insert_run, insert_task

# Fridays at 15:30 in Nairobi (UTC+3), as a CBK bulletin task might run.
FRIDAY_CRON = "30 15 * * 5"
NAIROBI = "Africa/Nairobi"
FRIDAY_1230_UTC = datetime(2026, 12, 18, 12, 30, tzinfo=UTC)
NOW = datetime(2026, 12, 18, 12, 31, tzinfo=UTC)
NEXT_FRIDAY_1230_UTC = datetime(2026, 12, 25, 12, 30, tzinfo=UTC)


def _recurring_task(postgresql: Connection, **overrides: object) -> UUID:
    values: dict[str, object] = {
        "trigger": "recurring",
        "cron": FRIDAY_CRON,
        "timezone": NAIROBI,
        "next_run_at": FRIDAY_1230_UTC,
    }
    return insert_task(postgresql, **(values | overrides))


def _runs(postgresql: Connection, task_id: UUID) -> list[tuple[object, ...]]:
    rows = postgresql.execute(
        "SELECT number, trigger, status FROM management.runs WHERE task_id = %s ORDER BY number",
        [task_id],
    ).fetchall()
    return [tuple(row) for row in rows]


def _next_run_at(postgresql: Connection, task_id: UUID) -> datetime | None:
    row = postgresql.execute(
        "SELECT next_run_at FROM management.tasks WHERE id = %s", [task_id]
    ).fetchone()
    assert row is not None
    value: datetime | None = row[0]
    return value


@time_machine.travel(NOW, tick=False)
def test_a_due_recurring_task_gets_a_run_and_is_dispatched(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    task_id = _recurring_task(postgresql)

    tick_schedule(runtime)

    assert _runs(postgresql, task_id) == [(1, "recurring", "queued")]
    assert sender.sent == [("runs.dispatch", (str(task_id),))]


@time_machine.travel(NOW, tick=False)
def test_the_next_run_moves_on_in_the_tasks_time_zone(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = _recurring_task(postgresql)

    tick_schedule(runtime)

    assert _next_run_at(postgresql, task_id) == NEXT_FRIDAY_1230_UTC


@time_machine.travel(NOW, tick=False)
def test_two_ticks_in_the_same_minute_create_one_run(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = _recurring_task(postgresql)

    tick_schedule(runtime)
    tick_schedule(runtime)

    assert len(_runs(postgresql, task_id)) == 1


@time_machine.travel(NOW, tick=False)
def test_two_ticks_at_the_same_moment_create_one_run(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = _recurring_task(postgresql)
    barrier = Barrier(2)

    def tick() -> None:
        barrier.wait()
        tick_schedule(runtime)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: tick(), range(2)))

    assert len(_runs(postgresql, task_id)) == 1


@time_machine.travel(NOW, tick=False)
def test_a_task_whose_last_run_is_still_going_gets_a_queued_run(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = _recurring_task(postgresql)
    insert_run(postgresql, task_id, status="running")

    tick_schedule(runtime)

    assert _runs(postgresql, task_id) == [(1, "one_off", "running"), (2, "recurring", "queued")]


@time_machine.travel(NOW, tick=False)
def test_after_downtime_one_catch_up_run_is_created(
    postgresql: Connection, runtime: Runtime
) -> None:
    a_month_ago = datetime(2026, 11, 20, 12, 30, tzinfo=UTC)
    task_id = _recurring_task(postgresql, next_run_at=a_month_ago)

    tick_schedule(runtime)

    assert len(_runs(postgresql, task_id)) == 1
    assert _next_run_at(postgresql, task_id) == NEXT_FRIDAY_1230_UTC


@time_machine.travel(NOW, tick=False)
def test_disabled_deleted_and_not_yet_due_tasks_are_skipped(
    postgresql: Connection, runtime: Runtime, sender: RecordingSender
) -> None:
    disabled = _recurring_task(postgresql, is_enabled=False)
    deleted = _recurring_task(postgresql, deleted_at=FRIDAY_1230_UTC)
    not_due = _recurring_task(postgresql, next_run_at=NEXT_FRIDAY_1230_UTC)

    tick_schedule(runtime)

    for task_id in (disabled, deleted, not_due):
        assert _runs(postgresql, task_id) == []
    assert sender.sent == []


@time_machine.travel(NOW, tick=False)
def test_a_recurring_task_with_no_next_run_is_given_one_without_running(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = _recurring_task(postgresql, next_run_at=None)

    tick_schedule(runtime)

    assert _runs(postgresql, task_id) == []
    assert _next_run_at(postgresql, task_id) == NEXT_FRIDAY_1230_UTC
