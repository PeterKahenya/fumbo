"""Playing whole runs with a scripted model: turns, runs, and what they left behind."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult

from graph.model import Script, ScriptedChatModel, ScriptedToolCall, ScriptedTurn
from runtime import Runtime
from tasks.runs import execute_run
from tests.conftest import Connection
from tests.factories import insert_run
from tests.structure_helpers import create_example_tables

USD_14 = {"currency": "USD", "observation_date": "2026-12-14", "kes_per_unit": 129.33}
USD_15 = {"currency": "USD", "observation_date": "2026-12-15", "kes_per_unit": 129.41}


def call(name: str, **args: Any) -> ScriptedToolCall:
    """One scripted tool call, with an id of its own."""
    return ScriptedToolCall(id=f"call_{uuid4().hex[:12]}", name=name, args=args)


def turn(*calls: ScriptedToolCall, says: str = "", tokens: int = 0) -> ScriptedTurn:
    """One scripted answer: what the model says and the tools it calls."""
    return ScriptedTurn(content=says, tool_calls=list(calls), tokens=tokens)


def playing(runtime: Runtime, *turns: ScriptedTurn) -> Runtime:
    """The same runtime with a model that plays `turns`."""
    return replace(runtime, model=ScriptedChatModel(scripts=[Script(turns=list(turns))]))


def dispatched_run(postgresql: Connection, task_id: UUID, **overrides: Any) -> UUID:
    """A run that is ready for `runs.execute`."""
    return insert_run(postgresql, task_id, dispatched_at="2026-12-18T10:00:00Z", **overrides)


def play(
    runtime: Runtime, postgresql: Connection, task_id: UUID, *turns: ScriptedTurn, **run: Any
) -> UUID:
    """Execute a new run of the task with a model that plays `turns`."""
    run_id = dispatched_run(postgresql, task_id, **run)
    execute_run(playing(runtime, *turns), run_id)
    return run_id


def with_tables(runtime: Runtime, postgresql: Connection, task_id: UUID) -> UUID:
    """Create the example tables and the currency USD, as an earlier run of the task did."""
    run_id = insert_run(postgresql, task_id, status="completed")
    create_example_tables(runtime, run_id)
    postgresql.execute(
        "INSERT INTO data.currencies (code, _run_id, _source_section) VALUES ('USD', %s, 1)",
        [run_id],
    )
    postgresql.commit()
    return run_id


def events(postgresql: Connection, run_id: UUID, type: str | None = None) -> list[tuple[str, Any]]:
    """The run's stored events, in order, optionally of one type."""
    rows = postgresql.execute(
        "SELECT type::text, payload FROM management.run_events WHERE run_id = %s ORDER BY seq",
        [run_id],
    ).fetchall()
    postgresql.commit()
    return [(row[0], row[1]) for row in rows if type is None or row[0] == type]


def run_row(postgresql: Connection, run_id: UUID) -> dict[str, Any]:
    """The run's status, error and summary."""
    row = postgresql.execute(
        "SELECT status::text, error, summary FROM management.runs WHERE id = %s", [run_id]
    ).fetchone()
    postgresql.commit()
    assert row is not None
    return {"status": row[0], "error": row[1], "summary": row[2]}


def stored(postgresql: Connection, table: str, columns: str) -> list[tuple[Any, ...]]:
    """The table's rows, as text, sorted."""
    rows = postgresql.execute(f"SELECT {columns} FROM data.{table} ORDER BY 1, 2").fetchall()
    postgresql.commit()
    return [tuple(row) for row in rows]


def approval_of(postgresql: Connection, run_id: UUID) -> dict[str, Any]:
    """The run's latest approval."""
    row = postgresql.execute(
        "SELECT id, status::text, extract(epoch FROM expires_at - requested_at), interrupt "
        "FROM management.approvals WHERE run_id = %s ORDER BY id DESC LIMIT 1",
        [run_id],
    ).fetchone()
    postgresql.commit()
    assert row is not None
    return {"id": row[0], "status": row[1], "seconds": int(row[2]), "interrupt": row[3]}


def operations_of(postgresql: Connection, run_id: UUID) -> list[dict[str, Any]]:
    """The run's operations, in order."""
    columns = ("id", "approval_id", "kind", "args", "preview", "target_rows", "status", "error")
    rows = postgresql.execute(
        f"SELECT {', '.join(columns)} FROM management.operations WHERE run_id = %s ORDER BY seq",
        [run_id],
    ).fetchall()
    postgresql.commit()
    return [dict(zip(columns, row, strict=True)) for row in rows]


def decide(postgresql: Connection, run_id: UUID, *decisions: tuple[str, str | None]) -> None:
    """Decide the waiting operations in order and close the approval, as the service does."""
    waiting = [o for o in operations_of(postgresql, run_id) if o["status"] == "proposed"]
    for operation, (status, feedback) in zip(waiting, decisions, strict=True):
        postgresql.execute(
            "UPDATE management.operations SET status = %s, feedback = %s, decided_at = now() "
            "WHERE id = %s",
            [status, feedback, operation["id"]],
        )
    postgresql.execute(
        "UPDATE management.approvals SET status = 'decided', resolved_at = now() "
        "WHERE run_id = %s AND status = 'pending'",
        [run_id],
    )
    postgresql.commit()


class ActingModel(ScriptedChatModel):
    """A scripted model that does something while it answers a given turn."""

    during: dict[int, Callable[[], None]]

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        reached = sum(isinstance(message, AIMessage) for message in messages)
        if reached in self.during:
            self.during[reached]()
        return super()._generate(messages, *args, **kwargs)


def acting(
    runtime: Runtime, during: dict[int, Callable[[], None]], *turns: ScriptedTurn
) -> Runtime:
    """Like `playing`, calling `during[n]` while the model answers turn n, from 0."""
    return replace(runtime, model=ActingModel(scripts=[Script(turns=list(turns))], during=during))


class WorkerLost(BaseException):
    """Ends a worker's work on the spot: nothing in the run's own code handles it."""


def lose_worker() -> None:
    """Stand in for a worker that is killed."""
    raise WorkerLost


def request_cancel(postgresql: Connection, run_id: UUID) -> None:
    """Ask for a running or waiting run to be cancelled, as the service does."""
    postgresql.execute(
        "UPDATE management.runs SET cancel_requested_at = now() WHERE id = %s", [run_id]
    )
    for table, status in (("approvals", "pending"), ("operations", "proposed")):
        postgresql.execute(
            f"UPDATE management.{table} SET status = 'cancelled' "
            "WHERE run_id = %s AND status::text = %s",
            [run_id, status],
        )
    postgresql.commit()
