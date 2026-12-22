"""Runs of different tasks changing the data store at the same moment (§5.3).

Each test holds one transaction open while another thread works, as two workers would.
"""

import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from crud.locks import lock_rows, lock_structure
from crud.rollback_plan import plan_rollback
from crud.rows import (
    RowError,
    RowFilter,
    SourceSection,
    apply_update,
    insert_rows,
    preview_update,
    search_rows,
)
from crud.structure import change_structure
from runtime import Runtime, Work, unit_of_work
from schema.operations import parse_operation
from tasks.rollback import plan_run_rollback, run_rollback
from tasks.runs import resume_run
from tests.agent_helpers import (
    USD_14,
    call,
    decide,
    operations_of,
    play,
    playing,
    run_row,
    stored,
    turn,
    with_tables,
)
from tests.conftest import Connection
from tests.factories import insert_row, insert_run, insert_task
from tests.structure_helpers import apply

SECTIONS = [SourceSection(1, "rates", [1])]
RATE = "/properties/exchange_rates/items/properties/kes_per_unit"
DONE = turn(says="Done.")
WHY = {"reason": "The bulletin calls for it.", "source_section": 1}
IS_14 = {"column": "observation_date", "op": "=", "value": "2026-12-14"}
WAIT_SECONDS = 10

type Background = Callable[[Callable[[], Any]], Future[Any]]


@pytest.fixture
def background() -> Iterator[Background]:
    """Run something in another thread, and hand back its future."""
    with ThreadPoolExecutor() as pool:
        yield pool.submit


@pytest.fixture
def task(postgresql: Connection) -> UUID:
    return insert_task(postgresql)


@pytest.fixture
def base(runtime: Runtime, postgresql: Connection, task: UUID) -> UUID:
    """A completed run that made the example tables and stored the currency USD."""
    return with_tables(runtime, postgresql, task)


def _another_run(postgresql: Connection, status: str = "completed") -> UUID:
    return insert_run(postgresql, insert_task(postgresql, name=f"Task {uuid4()}"), status=status)


def _insert(runtime: Runtime, run: UUID, table: str, rows: list[dict[str, Any]]) -> Any:
    with unit_of_work(runtime) as work:
        return insert_rows(work, run, table, rows, section=1, sections=SECTIONS)


def _until_waiting(work: Work) -> None:
    """Return once another connection waits for a lock: the data store's, or a row's."""
    query = text("SELECT count(*) FROM pg_locks WHERE NOT granted")
    deadline = time.monotonic() + WAIT_SECONDS
    while not work.connection.scalar(query):
        assert time.monotonic() < deadline, "nothing waited"
        time.sleep(0.02)


# --- Waiting -------------------------------------------------------------------------------


def _play_insert(runtime: Runtime, postgresql: Connection, task: UUID) -> Callable[[], Any]:
    row = call("insert_row", table="exchange_rates", row=USD_14, source_section=1)
    return lambda: play(runtime, postgresql, task, turn(row), DONE)


def _play_structure(runtime: Runtime, postgresql: Connection, task: UUID) -> Callable[[], Any]:
    note = {"type": "string", "title": "Note", "description": "Free text."}
    path = "/properties/exchange_rates/items/properties/note"
    operation = {"op": "add", "path": path, "value": note}
    column = call("add_column", operation=operation, **WHY)
    return lambda: play(runtime, postgresql, task, turn(column), DONE)


def _play_proposal(runtime: Runtime, postgresql: Connection, task: UUID) -> Callable[[], Any]:
    remove = call("remove_column", operation={"op": "remove", "path": RATE}, **WHY)
    return lambda: play(runtime, postgresql, task, turn(remove), DONE)


def _plan_rollback(runtime: Runtime, postgresql: Connection, task: UUID) -> Callable[[], Any]:
    run = insert_run(postgresql, task, status="completed")
    rollback = insert_row(postgresql, "rollbacks", {"run_id": run, "status": "planning"})
    return lambda: plan_run_rollback(runtime, rollback)


@pytest.mark.usefixtures("base")
@pytest.mark.parametrize("start", [_play_insert, _play_structure, _play_proposal, _plan_rollback])
def test_work_that_waits_for_the_data_store_holds_nothing_a_table_drop_needs(
    postgresql: Connection,
    runtime: Runtime,
    task: UUID,
    background: Background,
    start: Callable[[Runtime, Connection, UUID], Callable[[], Any]],
) -> None:
    """Dropping a table locks `runs`, which its rows refer to. Holding a run's row
    while waiting for the drop to finish would be a deadlock."""
    work_to_do = start(runtime, postgresql, task)
    with unit_of_work(runtime) as holder:
        lock_structure(holder)
        waiting = background(work_to_do)
        _until_waiting(holder)
        holder.connection.execute(text("SET LOCAL lock_timeout = '500ms'"))
        holder.connection.execute(text("LOCK TABLE management.runs IN ACCESS EXCLUSIVE MODE"))
    waiting.result(WAIT_SECONDS)


@pytest.mark.usefixtures("base")
def test_a_run_ends_by_checking_the_tables_when_nobody_is_changing_them(
    postgresql: Connection, runtime: Runtime, task: UUID, background: Background
) -> None:
    with unit_of_work(runtime) as holder:
        lock_structure(holder)
        waiting = background(lambda: play(runtime, postgresql, task, DONE))
        _until_waiting(holder)

    assert run_row(postgresql, waiting.result(WAIT_SECONDS))["status"] == "completed"


# --- Changes made meanwhile ----------------------------------------------------------------


RENAMES: dict[str, tuple[str, dict[str, Any]]] = {
    "table": (
        "change_table",
        {"op": "move", "from": "/properties/exchange_rates", "path": "/properties/fx"},
    ),
    "column": ("change_column", {"op": "move", "from": RATE, "path": f"{RATE}_mean"}),
}


@pytest.mark.usefixtures("base")
@pytest.mark.parametrize("renamed", RENAMES)
@pytest.mark.parametrize("write", ["insert", "update", "search"])
def test_a_table_renamed_while_a_write_waited_is_an_error_the_model_can_react_to(
    postgresql: Connection, runtime: Runtime, background: Background, renamed: str, write: str
) -> None:
    run, other = _another_run(postgresql, "running"), _another_run(postgresql)
    filters = [RowFilter(column="kes_per_unit", op="=", value=129.33)]
    _insert(runtime, run, "exchange_rates", [USD_14])
    with unit_of_work(runtime) as work:
        preview = preview_update(
            work,
            run,
            "exchange_rates",
            filters,
            {"kes_per_unit": 130},
            revision=False,
            section=1,
            sections=SECTIONS,
        )

    def _write() -> None:
        with unit_of_work(runtime) as work:
            if write == "insert":
                row = USD_14 | {"observation_date": "2026-12-15"}
                insert_rows(work, run, "exchange_rates", [row], section=1, sections=SECTIONS)
            elif write == "update":
                apply_update(work, run, preview)
            else:
                search_rows(work, "exchange_rates", filters, limit=5)

    started: list[Future[Any]] = []

    def _start_writing(work: Work, _: object) -> None:
        started.append(background(_write))
        _until_waiting(work)

    operation = parse_operation(*RENAMES[renamed])
    change_structure(runtime, other, operation, on_applied=_start_writing)
    with pytest.raises(RowError):
        started[0].result(WAIT_SECONDS)


@pytest.mark.usefixtures("base")
def test_a_change_counts_from_when_it_was_made_not_when_its_transaction_began(
    postgresql: Connection, runtime: Runtime
) -> None:
    """Else rolling back the first run would round what the second one stored after it."""
    first, second = _another_run(postgresql), _another_run(postgresql)
    exact = {"type": "number", "title": "KES per unit", "description": "Mean rate."}
    with unit_of_work(runtime) as work:
        work.connection.execute(text("SELECT now()"))
        apply(runtime, first, "change_column", {"op": "replace", "path": RATE, "value": exact})
        row = USD_14 | {"kes_per_unit": "1.23456789"}
        insert_rows(work, second, "exchange_rates", [row], section=1, sections=SECTIONS)

    with unit_of_work(runtime) as work:
        lock_structure(work)
        [blocked] = plan_rollback(work, first).blocked

    assert blocked["run_id"] == str(second)


@pytest.mark.usefixtures("base")
def test_everything_one_transaction_records_has_the_same_time(
    postgresql: Connection, runtime: Runtime, task: UUID
) -> None:
    row = call("insert_row", table="exchange_rates", row=USD_14, source_section=1)
    update = call(
        "update_rows",
        table="exchange_rates",
        filters=[IS_14],
        values={"kes_per_unit": 130},
        is_revision=False,
        **WHY,
    )
    run = play(runtime, postgresql, task, turn(row), turn(update), DONE)
    decide(postgresql, run, ("approved", None))
    resume_run(playing(runtime, turn(), turn(), DONE), run)

    assert [o["status"] for o in operations_of(postgresql, run)] == ["applied", "applied"]
    times = postgresql.execute(
        "SELECT o.applied_at, r._inserted_at, c.changed_at FROM data.exchange_rates r, "
        "management.operations o LEFT JOIN management.row_changes c ON c.operation_id = o.id "
        "WHERE o.run_id = %s ORDER BY o.seq",
        [run],
    ).fetchall()
    assert times[0][0] == times[0][1]
    assert times[1][0] == times[1][2] > times[0][0]


# --- Deadlocks -----------------------------------------------------------------------------


@pytest.mark.usefixtures("base")
def test_two_runs_can_store_the_same_rows_in_opposite_orders(
    postgresql: Connection, runtime: Runtime, background: Background
) -> None:
    runs = [_another_run(postgresql, "running") for _ in range(2)]
    for attempt in range(10):
        rows = [{"code": f"{attempt}-{number}"} for number in range(1000)]
        both = [
            background(partial(_insert, runtime, run, "currencies", given))
            for run, given in zip(runs, (rows, rows[::-1]), strict=True)
        ]
        assert sum(done.result(WAIT_SECONDS).inserted for done in both) == 1000


@pytest.mark.usefixtures("base")
def test_a_write_that_loses_a_deadlock_is_tried_again(
    postgresql: Connection, runtime: Runtime, task: UUID, background: Background
) -> None:
    other = _another_run(postgresql, "running")
    insert = text("INSERT INTO data.currencies (code, _run_id) VALUES (:code, :run)")
    rows = call(
        "insert_rows", table="currencies", rows=[{"code": "A"}, {"code": "B"}], source_section=1
    )
    with unit_of_work(runtime) as holder:
        lock_rows(holder)
        holder.connection.execute(insert, {"code": "B", "run": other})
        waiting = background(lambda: play(runtime, postgresql, task, turn(rows), DONE))
        _until_waiting(holder)
        holder.connection.execute(insert, {"code": "A", "run": other})

    run = waiting.result(WAIT_SECONDS)
    assert run_row(postgresql, run)["status"] == "completed"
    assert [row[0] for row in stored(postgresql, "currencies", "code, _run_id")] == [
        "A",
        "B",
        "USD",
    ]


@pytest.mark.usefixtures("base")
def test_a_rollback_and_a_row_write_at_the_same_moment_both_succeed(
    postgresql: Connection,
    runtime: Runtime,
    task: UUID,
    background: Background,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    undone = _another_run(postgresql)
    apply(
        runtime,
        undone,
        "create_table",
        {
            "op": "add",
            "path": "/properties/notes",
            "value": {
                "name": "notes",
                "title": "Notes",
                "description": "Notes.",
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {
                            "type": "string",
                            "title": "Id",
                            "description": "Id.",
                            "x-primary-key": True,
                        }
                    },
                },
            },
        },
    )
    rollback = insert_row(postgresql, "rollbacks", {"run_id": undone, "status": "planning"})
    plan_run_rollback(runtime, rollback)
    postgresql.execute("UPDATE management.rollbacks SET confirmed_at = now()")
    postgresql.commit()
    started: list[Future[Any]] = []

    def _plan(work: Work, run_id: UUID) -> Any:
        started.append(background(_play_insert(runtime, postgresql, task)))
        _until_waiting(work)
        return plan_rollback(work, run_id)

    monkeypatch.setattr("tasks.rollback.plan_rollback", _plan)
    run_rollback(runtime, rollback)

    run = started[0].result(WAIT_SECONDS)
    assert run_row(postgresql, run)["status"] == "completed"
    assert run_row(postgresql, undone)["status"] == "rolled_back"
