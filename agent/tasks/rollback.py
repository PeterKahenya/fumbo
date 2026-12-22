"""Planning and running rollbacks (architecture §5.10).

A rollback is asked for, confirmed and cancelled in the service. It's planned and run
here, because only the agent's role may change the data store.
"""

import logging
import time
from typing import Any
from uuid import UUID

import psycopg
from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from psycopg.errors import LockNotAvailable
from pydantic import JsonValue
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError

from crud.events import append_event
from crud.locks import lock_dispatch, lock_structure
from crud.rollback import RollbackError, apply_rollback
from crud.rollback_plan import plan_rollback
from crud.runs import FINISHED_STATUSES, has_active_run, has_running_rollback
from crud.structure import DDL_LOCK_ATTEMPTS, DDL_LOCK_TIMEOUT_MS, DDL_RETRY_BACKOFF_SECONDS
from logs import bind_run
from runtime import Runtime, Work, unit_of_work, worker_runtime
from tasks.heartbeat import heartbeat
from tasks.runs import RUN_TIME_LIMIT_SECONDS, UNEXPECTED_ERROR

logger = logging.getLogger(__name__)

NOT_FINISHED = "Only completed, failed and cancelled runs can be rolled back."
STORE_BUSY = (
    "The data store is busy: another query held a table too long, so nothing was changed. "
    "Try again shortly."
)


class _NoLongerRunningError(Exception):
    """The rollback was ended by someone else, so this worker's changes mustn't commit."""


# --- Planning ------------------------------------------------------------------------------


def plan_run_rollback(runtime: Runtime, rollback_id: UUID) -> bool:
    """Work out what a rollback would undo, and have it wait for an admin to confirm.

    Args:
        runtime: The worker's runtime.
        rollback_id: The rollback to plan.

    Returns:
        Whether it was still to be planned, so a duplicate message does nothing.
    """
    try:
        with unit_of_work(runtime) as work:
            rollbacks, runs = work.tables.rollbacks, work.tables.runs
            asked = work.connection.execute(
                select(rollbacks.c.run_id, runs.c.status)
                .join(runs, runs.c.id == rollbacks.c.run_id)
                .where(rollbacks.c.id == rollback_id, rollbacks.c.status == "planning")
                .with_for_update(of=rollbacks)
            ).one_or_none()
            if asked is None:
                return False
            if asked.status not in FINISHED_STATUSES:
                _fail(work, rollback_id, "planning", NOT_FINISHED)
                return True
            # Nothing may change between the queries that the plan is made from.
            lock_structure(work.connection)
            _ask_to_confirm(work, rollback_id, plan_rollback(work, asked.run_id).to_json())
    except Exception:
        # Recorded so the rollback doesn't stay "planning", then raised for Celery to log.
        with unit_of_work(runtime) as work:
            _fail(work, rollback_id, "planning", UNEXPECTED_ERROR)
        raise
    return True


@shared_task(name="runs.plan_rollback")
def plan(rollback_id: str) -> None:
    """Celery task: plan a rollback."""
    plan_run_rollback(worker_runtime(), UUID(rollback_id))


def _ask_to_confirm(work: Work, rollback_id: UUID, plan: dict[str, Any]) -> None:
    rollbacks = work.tables.rollbacks
    run_id = work.connection.scalar(
        update(rollbacks)
        .where(rollbacks.c.id == rollback_id, rollbacks.c.status.in_(("planning", "running")))
        .values(
            status="awaiting_confirmation",
            plan=plan,
            confirmed_by=None,
            confirmed_at=None,
            started_at=None,
            heartbeat_at=None,
        )
        .returning(rollbacks.c.run_id)
    )
    if run_id is None:
        raise _NoLongerRunningError
    _log(work, run_id, rollback_id, "awaiting_confirmation", plan=plan)


# --- Running -------------------------------------------------------------------------------


def run_rollback(runtime: Runtime, rollback_id: UUID) -> bool:
    """Undo a run as its confirmed rollback planned, then dispatch the run's task.

    It plans again first. If the plan has changed, because a newer run now depends on
    something, nothing is undone and an admin has to confirm the new plan.

    Args:
        runtime: The worker's runtime.
        rollback_id: The rollback to run.

    Returns:
        Whether it was started. It isn't if it's not confirmed, or while a run or
        another rollback of the same task is active; `runs.dispatch`, which follows
        each of those, sends it again.
    """
    with unit_of_work(runtime) as work:
        rollbacks, runs = work.tables.rollbacks, work.tables.runs
        run = work.connection.execute(
            select(runs.c.id, runs.c.task_id)
            .join(rollbacks, rollbacks.c.run_id == runs.c.id)
            .where(rollbacks.c.id == rollback_id)
        ).one()
        lock_dispatch(work.connection, run.task_id)
        if has_active_run(work, run.task_id) or has_running_rollback(work, run.task_id):
            return False
        started = work.connection.scalar(
            update(rollbacks)
            .where(
                rollbacks.c.id == rollback_id,
                rollbacks.c.status == "awaiting_confirmation",
                rollbacks.c.confirmed_at.is_not(None),
            )
            .values(status="running", started_at=func.now(), heartbeat_at=func.now())
            .returning(rollbacks.c.id)
        )
        if started is None:
            return False
        _log(work, run.id, rollback_id, "running")
    with bind_run(run.id, run.task_id):
        _work_on(runtime, rollback_id, run.id, run.task_id)
    return True


@shared_task(name="runs.rollback", soft_time_limit=RUN_TIME_LIMIT_SECONDS)
def rollback(rollback_id: str) -> None:
    """Celery task: run a confirmed rollback."""
    run_rollback(worker_runtime(), UUID(rollback_id))


def _work_on(runtime: Runtime, rollback_id: UUID, run_id: UUID, task_id: UUID) -> None:
    """Take a running rollback to its end."""

    def _beat(work: Work) -> None:
        rollbacks = work.tables.rollbacks
        work.connection.execute(
            update(rollbacks)
            .where(rollbacks.c.id == rollback_id, rollbacks.c.status == "running")
            .values(heartbeat_at=func.now())
        )

    try:
        with heartbeat(runtime, _beat):
            _undo_when_free(runtime, rollback_id, run_id, task_id)
    except _NoLongerRunningError:
        logger.warning("The rollback was ended elsewhere; this worker changed nothing")
    except RollbackError as e:
        fail_rollback(runtime, rollback_id, str(e))
    except SoftTimeLimitExceeded:
        limit = f"{RUN_TIME_LIMIT_SECONDS // 3600}-hour limit"
        fail_rollback(
            runtime, rollback_id, f"The rollback reached its {limit}, so nothing was changed."
        )
    except Exception:
        # Recorded so the rollback doesn't stay "running", then raised for Celery to log.
        fail_rollback(runtime, rollback_id, UNEXPECTED_ERROR)
        raise


def _undo_when_free(runtime: Runtime, rollback_id: UUID, run_id: UUID, task_id: UUID) -> None:
    """Undo the run, retrying if another query holds one of its tables."""
    for attempt in range(DDL_LOCK_ATTEMPTS):
        try:
            with unit_of_work(runtime) as work:
                _undo(work, rollback_id, run_id)
                work.send("runs.dispatch", str(task_id))
        except (DBAPIError, psycopg.Error) as e:
            original = e.orig if isinstance(e, DBAPIError) else e
            if not isinstance(original, LockNotAvailable):
                raise
            if attempt == DDL_LOCK_ATTEMPTS - 1:
                raise RollbackError(STORE_BUSY) from e
            logger.info("A table lock is held elsewhere; retrying the rollback")
            time.sleep(DDL_RETRY_BACKOFF_SECONDS * 2**attempt)
        else:
            return


def _undo(work: Work, rollback_id: UUID, run_id: UUID) -> None:
    """Plan again and, if the plan is still the confirmed one, carry it out.

    The rollback's own row is only changed at the end. Until then it stays unlocked, so
    that heartbeats get through.
    """
    rollbacks, runs = work.tables.rollbacks, work.tables.runs
    work.connection.execute(
        select(func.set_config("lock_timeout", f"{int(DDL_LOCK_TIMEOUT_MS)}ms", True))
    )
    lock_structure(work.connection)
    plan = plan_rollback(work, run_id)
    confirmed = work.connection.scalar(
        select(rollbacks.c.plan).where(rollbacks.c.id == rollback_id)
    )
    if plan.to_json() != confirmed:
        _ask_to_confirm(work, rollback_id, plan.to_json())
        logger.info("The plan has changed since it was confirmed; asking again")
        return
    apply_rollback(work, plan, rollback_id)
    ended = work.connection.scalar(
        update(rollbacks)
        .where(rollbacks.c.id == rollback_id, rollbacks.c.status == "running")
        .values(status="completed", finished_at=func.now())
        .returning(rollbacks.c.id)
    )
    if ended is None:
        raise _NoLongerRunningError
    _log(work, run_id, rollback_id, "completed", plan=plan.to_json())
    if not plan.blocked:
        work.connection.execute(
            update(runs).where(runs.c.id == run_id).values(status="rolled_back")
        )
        append_event(work, run_id, "status", {"status": "rolled_back"})
    logger.info("Rolled the run back%s", "" if not plan.blocked else " in part")


def fail_rollback(runtime: Runtime, rollback_id: UUID, reason: str) -> None:
    """End a running rollback as failed, then dispatch the run's task.

    Args:
        runtime: The worker's runtime.
        rollback_id: The rollback. If it's no longer running, nothing happens.
        reason: Why it failed, in plain words.
    """
    with unit_of_work(runtime) as work:
        runs = work.tables.runs
        run_id = _fail(work, rollback_id, "running", reason)
        if run_id is not None:
            task_id = work.connection.scalar(select(runs.c.task_id).where(runs.c.id == run_id))
            work.send("runs.dispatch", str(task_id))


def _fail(work: Work, rollback_id: UUID, status: str, reason: str) -> UUID | None:
    rollbacks = work.tables.rollbacks
    run_id: UUID | None = work.connection.scalar(
        update(rollbacks)
        .where(rollbacks.c.id == rollback_id, rollbacks.c.status == status)
        .values(status="failed", error=reason, finished_at=func.now())
        .returning(rollbacks.c.run_id)
    )
    if run_id is not None:
        _log(work, run_id, rollback_id, "failed", reason=reason)
    return run_id


def _log(work: Work, run_id: UUID, rollback_id: UUID, status: str, **details: JsonValue) -> None:
    """Write the rollback's new state to the log of the run."""
    append_event(
        work, run_id, "rollback", {"rollback_id": str(rollback_id), "status": status, **details}
    )
