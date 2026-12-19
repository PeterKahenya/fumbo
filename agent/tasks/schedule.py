"""Starting recurring tasks on their schedule (architecture §5.3)."""

import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from celery import shared_task
from croniter import croniter
from sqlalchemy import or_, select, update

from crud.runs import create_run
from runtime import Runtime, unit_of_work, worker_runtime

logger = logging.getLogger(__name__)


def tick_schedule(runtime: Runtime) -> None:
    """Queue a run of every enabled recurring task that is due, and move its schedule on.

    The next run is worked out from now in the task's time zone, so a task whose
    scheduled times were missed while beat was down gets one catch-up run, not one
    for each missed time. A recurring task with no next run yet is given one
    without running. Due tasks are locked and skipped by a concurrent tick, so two
    ticks at once never queue a task twice.

    Args:
        runtime: The worker's runtime.
    """
    now = datetime.now(UTC)
    with unit_of_work(runtime) as work:
        tasks = work.tables.tasks
        due = work.connection.execute(
            select(tasks.c.id, tasks.c.cron, tasks.c.timezone, tasks.c.next_run_at)
            .where(
                tasks.c.trigger == "recurring",
                tasks.c.is_enabled,
                tasks.c.deleted_at.is_(None),
                or_(tasks.c.next_run_at.is_(None), tasks.c.next_run_at <= now),
            )
            .with_for_update(skip_locked=True)
        ).all()
        for task in due:
            if task.next_run_at is not None:
                run = create_run(work, task.id, "recurring")
                work.send("runs.dispatch", str(task.id))
                logger.info("Queued run #%s of task %s", run.number, task.id)
            work.connection.execute(
                update(tasks)
                .where(tasks.c.id == task.id)
                .values(next_run_at=_next_time(task.cron, task.timezone, now))
            )


def _next_time(cron: str, timezone: str, after: datetime) -> datetime:
    """Return the first time after `after` that `cron` names, read in `timezone`, in UTC."""
    local = after.astimezone(ZoneInfo(timezone))
    return croniter(cron, local).get_next(datetime).astimezone(UTC)


@shared_task(name="schedule.tick")
def tick() -> None:
    """Celery task, every minute from beat: start recurring tasks that are due."""
    tick_schedule(worker_runtime())
