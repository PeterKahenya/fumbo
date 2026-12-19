"""Creating runs and numbering them within their task (architecture §5.3)."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy import insert, update

from runtime import Work

type RunTrigger = Literal["one_off", "recurring", "file_arrival", "rerun"]

ACTIVE_STATUSES = ("running", "awaiting_approval")
"""With a run that is queued and already dispatched, the states that count as active."""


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
