"""Dispatching and executing runs, one active run per task (architecture §5.3).

The Celery tasks are thin: each calls a plain function with the worker's runtime,
and those functions are what the tests call.
"""

import logging
from typing import Literal
from uuid import UUID

from celery import shared_task
from pydantic import JsonValue
from sqlalchemy import and_, exists, func, or_, select, update

from crud.approvals import approval_payload
from crud.events import append_event
from crud.locks import lock_dispatch
from crud.notifications import notify_admins, run_name
from crud.operations import drop_unfinished_operations
from crud.runs import ACTIVE_STATUSES
from crud.summary import build_summary
from graph.agent import run_agent
from graph.context import RunFailedError
from logs import bind_run
from runtime import Runtime, unit_of_work, worker_runtime
from sources import SourceError
from sources.load import is_unchanged, load_source

logger = logging.getLogger(__name__)


# --- Dispatch ------------------------------------------------------------------------------


def dispatch_task(runtime: Runtime, task_id: UUID) -> UUID | None:
    """Start the task's oldest queued run, unless another run of the task is active.

    Dispatches of one task are serialised by an advisory lock, so two at the same
    moment start at most one run. The chosen run is marked dispatched, and
    `runs.execute` is sent once that commits.

    Args:
        runtime: The worker's runtime.
        task_id: The task whose next run to start.

    Returns:
        The run that was dispatched, or `None` if one is already active or none is queued.
    """
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        lock_dispatch(work.connection, task_id)
        active = work.connection.scalar(
            select(
                exists().where(
                    runs.c.task_id == task_id,
                    or_(
                        runs.c.status.in_(ACTIVE_STATUSES),
                        and_(runs.c.status == "queued", runs.c.dispatched_at.is_not(None)),
                    ),
                )
            )
        )
        if active:
            return None
        run_id: UUID | None = work.connection.scalar(
            select(runs.c.id)
            .where(runs.c.task_id == task_id, runs.c.status == "queued")
            .order_by(runs.c.queued_at, runs.c.number)
            .limit(1)
        )
        if run_id is None:
            return None
        work.connection.execute(
            update(runs).where(runs.c.id == run_id).values(dispatched_at=func.now())
        )
        work.send("runs.execute", str(run_id))
    logger.info("Dispatched run %s of task %s", run_id, task_id)
    return run_id


@shared_task(name="runs.dispatch")
def dispatch(task_id: str) -> None:
    """Celery task: start the task's next queued run if none is active."""
    dispatch_task(worker_runtime(), UUID(task_id))


# --- Execute -------------------------------------------------------------------------------

UNEXPECTED_ERROR = (
    "Fumbo stopped because of an unexpected error. The details are in the worker's log."
)


def execute_run(runtime: Runtime, run_id: UUID) -> bool:
    """Run a dispatched run from start to finish, then dispatch its task again.

    Only a run that is queued and dispatched starts, so a redelivered message never
    runs a run twice.

    Args:
        runtime: The worker's runtime.
        run_id: The run to execute.

    Returns:
        Whether the run was started.
    """
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        task_id: UUID | None = work.connection.scalar(
            update(runs)
            .where(
                runs.c.id == run_id,
                runs.c.status == "queued",
                runs.c.dispatched_at.is_not(None),
            )
            .values(status="running", started_at=func.now(), heartbeat_at=func.now())
            .returning(runs.c.task_id)
        )
        if task_id is None:
            return False
        append_event(work, run_id, "status", {"status": "running"})
    with bind_run(run_id, task_id):
        _work_on(runtime, run_id)
    return True


@shared_task(name="runs.execute")
def execute(run_id: str) -> None:
    """Celery task: execute a dispatched run."""
    execute_run(worker_runtime(), UUID(run_id))


def resume_run(runtime: Runtime, run_id: UUID) -> bool:
    """Carry on with a run whose approval was closed.

    Args:
        runtime: The worker's runtime.
        run_id: The run.

    Returns:
        Whether the run was resumed. It isn't if it's not waiting, so a duplicate
        message does nothing, or if its approval is still open.
    """
    with unit_of_work(runtime) as work:
        runs, approvals = work.tables.runs, work.tables.approvals
        still_open = select(approvals.c.id).where(
            approvals.c.run_id == run_id, approvals.c.status == "pending"
        )
        task_id: UUID | None = work.connection.scalar(
            update(runs)
            .where(
                runs.c.id == run_id,
                runs.c.status == "awaiting_approval",
                ~still_open.exists(),
            )
            .values(status="running", heartbeat_at=func.now())
            .returning(runs.c.task_id)
        )
        if task_id is None:
            return False
        approval_id = work.connection.scalar(
            select(approvals.c.id)
            .where(approvals.c.run_id == run_id)
            .order_by(approvals.c.id.desc())
            .limit(1)
        )
        if approval_id is not None:
            append_event(work, run_id, "approval", approval_payload(work, approval_id))
        append_event(work, run_id, "status", {"status": "running"})
    with bind_run(run_id, task_id):
        _work_on(runtime, run_id)
    return True


@shared_task(name="runs.resume")
def resume(run_id: str) -> None:
    """Celery task: carry on with a run whose approval was closed."""
    resume_run(worker_runtime(), UUID(run_id))


def _work_on(runtime: Runtime, run_id: UUID) -> None:
    """Take a running run to its end, or to where it waits for an approval."""
    try:
        source = load_source(runtime, run_id)
        unchanged = is_unchanged(runtime, run_id, source)
        finished = unchanged or run_agent(runtime, run_id, source)
    except (SourceError, RunFailedError) as e:
        finish_run(runtime, run_id, "failed", reason=str(e))
    except Exception:
        # Recorded so the run doesn't stay "running", then raised for Celery to log.
        finish_run(runtime, run_id, "failed", reason=UNEXPECTED_ERROR)
        raise
    else:
        if finished:
            finish_run(runtime, run_id, "completed", source_unchanged=unchanged)


def finish_run(
    runtime: Runtime,
    run_id: UUID,
    status: Literal["completed", "failed", "cancelled"],
    *,
    reason: str | None = None,
    source_unchanged: bool = False,
) -> bool:
    """End a running run: its summary, status and events, and the task's next run.

    Args:
        runtime: The worker's runtime.
        run_id: The run.
        status: How it ended.
        reason: For a failed run, why, in plain words.
        source_unchanged: Whether it stopped because its source hadn't changed.

    Returns:
        Whether the run was still running, and so was ended.
    """
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        task_id = work.connection.scalar(
            update(runs)
            .where(runs.c.id == run_id, runs.c.status == "running")
            .values(status=status, error=reason, finished_at=func.now())
            .returning(runs.c.task_id)
        )
        if task_id is None:
            return False
        drop_unfinished_operations(work, run_id)
        summary = build_summary(work, run_id, source_unchanged=source_unchanged)
        work.connection.execute(update(runs).where(runs.c.id == run_id).values(summary=summary))
        append_event(work, run_id, "summary", summary)
        payload: dict[str, JsonValue] = {"status": status}
        if reason is not None:
            payload["reason"] = reason
        append_event(work, run_id, "status", payload)
        if status == "failed":
            notify_admins(
                work,
                "run_failed",
                title=f"{run_name(work, run_id)} failed",
                body=reason or "",
                run_id=run_id,
            )
        work.send("runs.dispatch", str(task_id))
    logger.info("Run %s", status)
    return True
