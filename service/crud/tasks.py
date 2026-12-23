"""Creating, reading and changing extraction tasks (spec 5)."""

from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from crud.access import every_table
from crud.catalogue import read_history
from crud.runs import create_run
from errors import ApiError, invalid, not_found
from models import File, Run, Task, User
from runtime import Work
from schema.tasks import (
    LatestRun,
    NewTask,
    TaskChange,
    TaskOut,
    TaskSummary,
    UploadRef,
    merge_task,
    task_problems,
)
from utils.files import resolve_inside_root
from utils.schedule import next_time

_FIELDS = tuple(NewTask.model_fields)
_STORED = TaskOut.model_fields.keys() - {"latest_run", "upload", "table_count", "created_by"}
_SCHEDULE_FIELDS = {"trigger", "cron", "timezone", "is_enabled"}


def _live_tasks() -> Select[Task, Run, File]:
    """Select the tasks that aren't deleted, each with its latest run and its upload, if any."""
    latest = and_(Run.task_id == Task.id, Run.number == Task.last_run_number)
    return (
        select(Task, Run, File)
        .outerjoin(Run, latest)
        .outerjoin(File, File.id == Task.upload_id)
        .where(Task.deleted_at.is_(None))
    )


def _related(run: Run | None, upload: File | None, table_count: int) -> dict[str, Any]:
    """Return what a task's description has from other tables."""
    return {
        "latest_run": run and LatestRun.model_validate(run),
        "upload": upload and UploadRef(id=upload.id, name=upload.original_name),
        "table_count": table_count,
    }


async def _count_tables(session: AsyncSession) -> Counter[UUID]:
    """Return how many tables each task fills."""
    history = await read_history(session, (await every_table(session)).keys())
    return Counter(task_id for tasks, _ in history.values() for task_id in tasks)


async def list_tasks(session: AsyncSession, *, containing: str = "") -> list[TaskSummary]:
    """Return every task that isn't deleted, by name, with how its latest run went.

    Args:
        session: The database session.
        containing: Only tasks with this in their name.
    """
    rows = await session.execute(
        _live_tasks()
        .where(Task.name.icontains(containing, autoescape=True))
        .order_by(func.lower(Task.name), Task.id)
    )
    counts = await _count_tables(session)
    return [
        TaskSummary.model_validate(task).model_copy(update=_related(run, upload, counts[task.id]))
        for task, run, upload in rows
    ]


async def read_task(session: AsyncSession, task_id: UUID) -> TaskOut:
    """Return everything about a task.

    Raises:
        ApiError: 404 if there's no such task, or it's deleted.
    """
    row = (await session.execute(_live_tasks().where(Task.id == task_id))).one_or_none()
    if row is None:
        raise not_found("That task")
    task, run, upload = row
    counts = await _count_tables(session)
    author = await session.scalar(select(User.display_name).where(User.id == task.created_by))
    values = {name: getattr(task, name) for name in _STORED}
    return TaskOut(**values, **_related(run, upload, counts[task.id]), created_by=author)


async def lock_task(session: AsyncSession, task_id: UUID) -> Task:
    """Return a task that isn't deleted, locked until the transaction ends.

    Raises:
        ApiError: 404 if there's no such task.
    """
    task = await session.get(Task, task_id, with_for_update=True, populate_existing=True)
    if task is None or task.deleted_at is not None:
        raise not_found("That task")
    return task


async def create_task(work: Work, root: Path, new: NewTask, created_by: UUID) -> Task:
    """Save a new task. A one-off task starts straight away.

    Args:
        work: The request's transaction.
        root: The files root, for checking a file's path.
        new: The task.
        created_by: The admin.

    Raises:
        ApiError: 422 if its fields don't go together, or 409 if its name is taken.
    """
    values = new.model_dump()
    await _check(work.session, root, values)
    task = Task(**values, is_enabled=True, created_by=created_by)
    task.next_run_at = _next_run_at(task)
    work.session.add(task)
    await _save(work.session)
    if task.trigger == "one_off":
        await create_run(work, task.id, "one_off", triggered_by=created_by)
    return task


async def change_task(
    work: Work, root: Path, task: Task, change: TaskChange, changed_by: UUID
) -> None:
    """Change a task, working out its next run again if its schedule changed.

    A task that becomes one-off starts straight away, as a new one does.

    Args:
        work: The request's transaction.
        root: The files root, for checking a file's path.
        task: The task, locked.
        change: What to change.
        changed_by: The admin.

    Raises:
        ApiError: 422 if its fields would no longer go together, or 409 if its new name
            is taken.
    """
    changes = change.changes()
    values = merge_task({field: getattr(task, field) for field in _FIELDS}, changes)
    await _check(work.session, root, values)
    becomes_one_off = task.trigger != "one_off" == values["trigger"]
    for field, value in values.items():
        setattr(task, field, value)
    if changes.keys() & _SCHEDULE_FIELDS:
        task.next_run_at = _next_run_at(task)
    await _save(work.session)
    if becomes_one_off:
        await create_run(work, task.id, "one_off", triggered_by=changed_by)


async def run_now(work: Work, task_id: UUID, triggered_by: UUID) -> Run:
    """Queue a run of a task that someone asked for, whatever its schedule says.

    Raises:
        ApiError: 404 if there's no such task, or 409 if files start it.
    """
    task = await lock_task(work.session, task_id)
    if task.trigger == "file_arrival":
        raise ApiError(409, "waits_for_files", "This task runs when a file arrives.")
    return await create_run(work, task_id, "one_off", triggered_by=triggered_by)


async def _check(session: AsyncSession, root: Path, values: dict[str, Any]) -> None:
    problems = task_problems(values)
    if values["source_path"] is not None and "source_path" not in problems:
        try:
            resolve_inside_root(root, values["source_path"])
        except ValueError as e:
            problems["source_path"] = str(e)
    if values["upload_id"] is not None and "upload_id" not in problems:
        upload = await session.get(File, values["upload_id"])
        if upload is None or upload.origin != "upload":
            problems["upload_id"] = "That upload doesn't exist."
    if problems:
        raise invalid(problems)


def _next_run_at(task: Task) -> datetime | None:
    if task.cron is None or not task.is_enabled:
        return None
    return next_time(task.cron, task.timezone, datetime.now(UTC))


async def _save(session: AsyncSession) -> None:
    try:
        await session.flush()
    except IntegrityError as e:
        message = "Another task already has that name."
        raise ApiError(409, "name_taken", message, fields={"name": message}) from e
