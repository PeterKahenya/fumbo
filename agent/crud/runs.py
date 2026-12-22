"""Creating runs and numbering them within their task (architecture §5.3)."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy import and_, exists, insert, or_, select, update

from runtime import Work

type RunTrigger = Literal["one_off", "recurring", "file_arrival", "rerun"]

ACTIVE_STATUSES = ("running", "awaiting_approval")
"""With a run that is queued and already dispatched, the states that count as active."""

FINISHED_STATUSES = ("completed", "failed", "cancelled")
"""The states a run can be rolled back from."""


@dataclass(frozen=True)
class NewRun:
    """A run just created: its id and its number within the task."""

    id: UUID
    number: int


def create_run(
    work: Work, task_id: UUID, trigger: RunTrigger, *, trigger_file_id: UUID | None = None
) -> NewRun:
    """Queue a new run of a task, numbered one after the task's latest run.

    The task's row stays locked until commit, so runs of one task created at the
    same moment get consecutive numbers that never repeat or skip.

    Args:
        work: The unit of work to create the run in.
        task_id: The task to run.
        trigger: Why the run was created.
        trigger_file_id: For a file-arrival run, the file that started it.

    Returns:
        The new run's id and number.

    Raises:
        LookupError: If there's no task with that id.
    """
    tasks, runs = work.tables.tasks, work.tables.runs
    number = work.connection.scalar(
        update(tasks)
        .where(tasks.c.id == task_id)
        .values(last_run_number=tasks.c.last_run_number + 1)
        .returning(tasks.c.last_run_number)
    )
    if number is None:
        raise LookupError(f"There's no task {task_id}.")
    run_id = work.connection.scalar(
        insert(runs)
        .values(task_id=task_id, number=number, trigger=trigger, trigger_file_id=trigger_file_id)
        .returning(runs.c.id)
    )
    return NewRun(id=run_id, number=number)


def has_active_run(work: Work, task_id: UUID) -> bool:
    """Tell whether a run of the task is running, waiting for approval or dispatched.

    Args:
        work: The unit of work, holding the task's dispatch lock.
        task_id: The task.
    """
    runs = work.tables.runs
    return bool(
        work.connection.scalar(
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
    )


def has_running_rollback(work: Work, task_id: UUID) -> bool:
    """Tell whether a run of the task is being rolled back.

    Args:
        work: The unit of work, holding the task's dispatch lock.
        task_id: The task.
    """
    runs, rollbacks = work.tables.runs, work.tables.rollbacks
    return bool(
        work.connection.scalar(
            select(
                exists().where(
                    rollbacks.c.run_id == runs.c.id,
                    runs.c.task_id == task_id,
                    rollbacks.c.status == "running",
                )
            )
        )
    )
