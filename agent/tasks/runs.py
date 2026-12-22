"""Dispatching and executing runs, one active run per task (architecture §5.3).

The Celery tasks are thin: each calls a plain function with the worker's runtime,
and those functions are what the tests call.
"""

import logging
from typing import Literal
from uuid import UUID

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from pydantic import JsonValue
from sqlalchemy import func, select, update

from crud.approvals import approval_payload
from crud.events import append_event
from crud.locks import lock_dispatch
from crud.notifications import notify_admins, run_name
from crud.operations import drop_unfinished_operations
from crud.runs import has_active_run, has_running_rollback
from crud.summary import build_summary
from graph.agent import run_agent
from graph.context import (
    RunCancelledError,
    RunFailedError,
    RunTakenOverError,
    WorkerStoppingError,
    check_may_continue,
)
from logs import bind_run
from runtime import Runtime, Work, unit_of_work, worker_runtime
from sources import SourceError
from sources.load import is_unchanged, load_source
from tasks.heartbeat import heartbeat

logger = logging.getLogger(__name__)


# --- Dispatch ------------------------------------------------------------------------------


def dispatch_task(runtime: Runtime, task_id: UUID) -> UUID | None:
    """Start the task's oldest queued run, unless another run of the task is active.

    A rollback that is running counts as an active run. One that was confirmed and
    waited for its turn goes first.

    Dispatches of one task are serialised by an advisory lock, so two at the same
    moment start at most one run. The chosen run is marked dispatched, and
    `runs.execute` is sent once that commits.

    Args:
        runtime: The worker's runtime.
        task_id: The task whose next run to start.

    Returns:
        The run that was dispatched, or `None` if one is already active, none is queued
        or a rollback goes first.
    """
    with unit_of_work(runtime) as work:
        runs, rollbacks = work.tables.runs, work.tables.rollbacks
        lock_dispatch(work.connection, task_id)
        if has_active_run(work, task_id) or has_running_rollback(work, task_id):
            return None
        rollback_id = work.connection.scalar(
            select(rollbacks.c.id)
            .join(runs, runs.c.id == rollbacks.c.run_id)
            .where(
                runs.c.task_id == task_id,
                rollbacks.c.status == "awaiting_confirmation",
                rollbacks.c.confirmed_at.is_not(None),
            )
            .order_by(rollbacks.c.confirmed_at)
            .limit(1)
        )
        if rollback_id is not None:
            work.send("runs.rollback", str(rollback_id))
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

RUN_TIME_LIMIT_SECONDS = 2 * 60 * 60  # for one stretch of work; waiting for a decision is free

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
        started = work.connection.execute(
            update(runs)
            .where(
                runs.c.id == run_id,
                runs.c.status == "queued",
                runs.c.dispatched_at.is_not(None),
            )
            .values(status="running", started_at=func.now(), heartbeat_at=func.now())
            .returning(runs.c.task_id, runs.c.recoveries)
        ).one_or_none()
        if started is None:
            return False
        append_event(work, run_id, "status", {"status": "running"})
    with bind_run(run_id, started.task_id):
        _work_on(runtime, run_id, started.recoveries)
    return True


@shared_task(name="runs.execute", soft_time_limit=RUN_TIME_LIMIT_SECONDS)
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
        resumed = work.connection.execute(
            update(runs)
            .where(
                runs.c.id == run_id,
                runs.c.status == "awaiting_approval",
                ~still_open.exists(),
            )
            .values(status="running", heartbeat_at=func.now())
            .returning(runs.c.task_id, runs.c.recoveries)
        ).one_or_none()
        if resumed is None:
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
    with bind_run(run_id, resumed.task_id):
        _work_on(runtime, run_id, resumed.recoveries)
    return True


@shared_task(name="runs.resume", soft_time_limit=RUN_TIME_LIMIT_SECONDS)
def resume(run_id: str) -> None:
    """Celery task: carry on with a run whose approval was closed."""
    resume_run(worker_runtime(), UUID(run_id))


def recover_run(runtime: Runtime, run_id: UUID) -> bool:
    """Carry on, from its last step, with a run that another worker left.

    A run is left without a heartbeat when its worker shut down, or when the sweep
    found that its worker was lost. Taking the run gives it a heartbeat again, so a
    duplicate message does nothing.

    Args:
        runtime: The worker's runtime.
        run_id: The run.

    Returns:
        Whether this worker took the run.
    """
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        taken = work.connection.execute(
            update(runs)
            .where(runs.c.id == run_id, runs.c.status == "running", runs.c.heartbeat_at.is_(None))
            .values(heartbeat_at=func.now())
            .returning(runs.c.task_id, runs.c.recoveries)
        ).one_or_none()
    if taken is None:
        return False
    with bind_run(run_id, taken.task_id):
        _work_on(runtime, run_id, taken.recoveries)
    return True


@shared_task(name="runs.recover", soft_time_limit=RUN_TIME_LIMIT_SECONDS)
def recover(run_id: str) -> None:
    """Celery task: carry on with a run that another worker left."""
    recover_run(worker_runtime(), UUID(run_id))


def _work_on(runtime: Runtime, run_id: UUID, attempt: int) -> None:
    """Take a running run to its end, or to where it waits for an approval."""

    def _beat(work: Work) -> None:
        runs = work.tables.runs
        work.connection.execute(
            update(runs)
            .where(runs.c.id == run_id, runs.c.status == "running", runs.c.recoveries == attempt)
            .values(heartbeat_at=func.now())
        )

    try:
        with heartbeat(runtime, _beat):
            unchanged, finished = _process(runtime, run_id, attempt)
    except RunCancelledError:
        finish_run(runtime, run_id, "cancelled", attempt=attempt)
    except RunTakenOverError:
        logger.warning("The run is no longer this worker's; leaving it")
    except WorkerStoppingError:
        _leave_for_another_worker(runtime, run_id, attempt)
    except (SourceError, RunFailedError) as e:
        finish_run(runtime, run_id, "failed", attempt=attempt, reason=str(e))
    except SoftTimeLimitExceeded:
        reason = f"The run reached its {RUN_TIME_LIMIT_SECONDS // 3600}-hour limit"
        finish_run(
            runtime, run_id, "failed", attempt=attempt, reason=f"{reason} before it finished."
        )
    except Exception:
        # Recorded so the run doesn't stay "running", then raised for Celery to log.
        finish_run(runtime, run_id, "failed", attempt=attempt, reason=UNEXPECTED_ERROR)
        raise
    else:
        if finished:
            finish_run(runtime, run_id, "completed", attempt=attempt, source_unchanged=unchanged)


def _process(runtime: Runtime, run_id: UUID, attempt: int) -> tuple[bool, bool]:
    """Read the source and run the agent on it.

    Returns:
        Whether the source was unchanged, and whether the run is finished.
    """
    with unit_of_work(runtime) as work:
        check_may_continue(work, run_id, attempt)
    source = load_source(runtime, run_id)
    if is_unchanged(runtime, run_id, source):
        return True, True
    return False, run_agent(runtime, run_id, source, attempt=attempt)


def _leave_for_another_worker(runtime: Runtime, run_id: UUID, attempt: int) -> None:
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        work.connection.execute(
            update(runs)
            .where(runs.c.id == run_id, runs.c.status == "running", runs.c.recoveries == attempt)
            .values(heartbeat_at=None)
        )
        work.send("runs.recover", str(run_id))
    logger.info("The worker is stopping; another carries on with the run")


def finish_run(
    runtime: Runtime,
    run_id: UUID,
    status: Literal["completed", "failed", "cancelled"],
    *,
    attempt: int,
    reason: str | None = None,
    source_unchanged: bool = False,
) -> bool:
    """End a running run: its summary, status and events, and the task's next run.

    Args:
        runtime: The worker's runtime.
        run_id: The run.
        status: How it ended.
        attempt: How many times the run had been recovered when it was last looked at.
            If it was recovered since, it's another worker's, and nothing happens.
        reason: For a failed run, why, in plain words.
        source_unchanged: Whether it stopped because its source hadn't changed.

    Returns:
        Whether the run was still running, and so was ended.
    """
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        task_id = work.connection.scalar(
            update(runs)
            .where(runs.c.id == run_id, runs.c.status == "running", runs.c.recoveries == attempt)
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
