"""Dispatching and executing runs, one active run per task (architecture §5.3).

The Celery tasks are thin: each calls a plain function with the worker's runtime,
and those functions are what the tests call.
"""

import logging
from uuid import UUID

from celery import shared_task
from sqlalchemy import and_, exists, func, or_, select, update

from crud.events import append_event
from crud.locks import lock_dispatch
from crud.runs import ACTIVE_STATUSES
from logs import bind_run
from runtime import Runtime, unit_of_work, worker_runtime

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
        logger.info("Run started")
        with unit_of_work(runtime) as work:
            runs = work.tables.runs
            work.connection.execute(
                update(runs)
                .where(runs.c.id == run_id, runs.c.status == "running")
                .values(status="completed", finished_at=func.now())
            )
            append_event(work, run_id, "status", {"status": "completed"})
            work.send("runs.dispatch", str(task_id))
        logger.info("Run completed")
    return True


@shared_task(name="runs.execute")
def execute(run_id: str) -> None:
    """Celery task: execute a dispatched run."""
    execute_run(worker_runtime(), UUID(run_id))
