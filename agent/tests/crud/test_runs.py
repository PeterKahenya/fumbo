"""Creating runs and numbering them within their task (architecture §5.3, plan F5.1)."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import pytest
from sqlalchemy import select

from crud.runs import create_run
from runtime import Runtime, unit_of_work
from tests.conftest import Connection
from tests.factories import insert_run, insert_task


def _numbers(runtime: Runtime, task_id: UUID) -> list[int]:
    runs = runtime.database.tables.runs
    with runtime.database.engine.connect() as conn:
        return list(
            conn.scalars(select(runs.c.number).where(runs.c.task_id == task_id).order_by("number"))
        )


def test_runs_are_numbered_one_two_three_within_their_task(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = insert_task(postgresql)

    for _ in range(3):
        with unit_of_work(runtime) as work:
            create_run(work, task_id, "recurring")

    assert _numbers(runtime, task_id) == [1, 2, 3]


def test_a_new_run_is_queued_with_its_trigger(postgresql: Connection, runtime: Runtime) -> None:
    task_id = insert_task(postgresql)

    with unit_of_work(runtime) as work:
        run = create_run(work, task_id, "recurring")

    row = postgresql.execute(
        "SELECT status, trigger, dispatched_at FROM management.runs WHERE id = %s", [run.id]
    ).fetchone()
    assert row == ("queued", "recurring", None)
    assert run.number == 1


def test_two_runs_created_at_the_same_moment_get_consecutive_numbers(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = insert_task(postgresql)
    barrier = Barrier(2)

    def create() -> int:
        with unit_of_work(runtime) as work:
            barrier.wait()
            return create_run(work, task_id, "recurring").number

    with ThreadPoolExecutor(max_workers=2) as pool:
        numbers = sorted(pool.map(lambda _: create(), range(2)))

    assert numbers == [1, 2]


def test_a_cancelled_run_keeps_its_number_and_the_next_run_takes_the_one_after(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = insert_task(postgresql)
    insert_run(postgresql, task_id, status="cancelled")

    with unit_of_work(runtime) as work:
        run = create_run(work, task_id, "recurring")

    assert run.number == 2


def test_a_file_arrival_run_names_the_file_that_triggered_it(
    postgresql: Connection, runtime: Runtime
) -> None:
    task_id = insert_task(
        postgresql, source="watched", watch_pattern="*.pdf", trigger="file_arrival", source_url=None
    )
    file_id = postgresql.execute(
        "INSERT INTO management.files (origin, path, original_name, sha256, size_bytes) "
        "VALUES ('watched', 'watched/a.pdf', 'a.pdf', 'abc', 1) RETURNING id"
    ).fetchone()
    postgresql.commit()
    assert file_id is not None

    with unit_of_work(runtime) as work:
        run = create_run(work, task_id, "file_arrival", trigger_file_id=file_id[0])

    row = postgresql.execute(
        "SELECT trigger_file_id FROM management.runs WHERE id = %s", [run.id]
    ).fetchone()
    assert row == (file_id[0],)


def test_creating_a_run_for_an_unknown_task_is_refused(runtime: Runtime) -> None:
    with pytest.raises(LookupError, match="no task"), unit_of_work(runtime) as work:
        create_run(work, UUID(int=1), "recurring")
