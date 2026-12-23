"""Starting, finding, cancelling and re-running runs (spec 5, 11)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import ColumnElement, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from crud.approvals import cancel_approval
from crud.changes import count_changes
from crud.titles import read_titles
from errors import ApiError, not_found
from models import Approval, File, Rollback, Run, RunEvent, Source, Task, User
from models.runs import RunStatus, RunTrigger
from runtime import Work
from schema.runs import (
    ListedRun,
    RollbackRef,
    RunChanges,
    RunOut,
    RunRef,
    RunSummary,
    RunTask,
    SourceOut,
)
from utils.pagination import cut_page

ACTIVE_STATUSES: frozenset[RunStatus] = frozenset({"queued", "running", "awaiting_approval"})


async def create_run(
    work: Work,
    task_id: UUID,
    trigger: RunTrigger,
    *,
    triggered_by: UUID,
    rerun_of: Run | None = None,
) -> Run:
    """Queue a run numbered after the task's latest, and have the agent start it.

    The task's row stays locked until the transaction ends, so runs made at the same moment
    get consecutive numbers.

    Args:
        work: The request's transaction.
        task_id: The task to run.
        trigger: Why the run is made.
        triggered_by: The admin who asked for it.
        rerun_of: The run it repeats, with the same file.
    """
    number = await work.session.scalar(
        update(Task)
        .where(Task.id == task_id)
        # `updated_at` says when an admin last edited the task, so a run leaves it alone.
        .values(last_run_number=Task.last_run_number + 1, updated_at=Task.updated_at)
        .returning(Task.last_run_number)
    )
    run = Run(
        task_id=task_id,
        number=number,
        trigger=trigger,
        triggered_by=triggered_by,
        rerun_of_id=rerun_of and rerun_of.id,
        trigger_file_id=rerun_of and rerun_of.trigger_file_id,
    )
    work.session.add(run)
    await work.session.flush()
    work.send("runs.dispatch", str(task_id))
    return run


def was_rolled_back_in_part() -> ColumnElement[bool]:
    """Return the condition that some of a run is undone, and some isn't."""
    # A rollback that left nothing behind gives the run the status `rolled_back`.
    done = exists().where(Rollback.run_id == Run.id, Rollback.status == "completed")
    return done & (Run.status != "rolled_back")


def summarise_run(run: Run, task: Task, is_partly_rolled_back: bool) -> RunSummary:
    """Describe a run as lists show it."""
    return RunSummary(
        id=run.id,
        task=RunTask.of(task),
        number=run.number,
        trigger=run.trigger,
        status=run.status,
        queued_at=run.queued_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        cancel_requested_at=run.cancel_requested_at,
        error=run.error,
        is_partly_rolled_back=is_partly_rolled_back,
    )


async def list_runs(
    session: AsyncSession,
    *,
    task_id: UUID | None,
    statuses: Sequence[RunStatus],
    before: UUID | None,
    limit: int,
) -> tuple[list[ListedRun], bool]:
    """Return a page of runs, newest first, and whether there are more.

    Args:
        session: The database session.
        task_id: Only runs of this task.
        statuses: Only runs with one of these; empty means any.
        before: Only runs made before this one.
        limit: The most runs to return.
    """
    query = select(Run, Task, was_rolled_back_in_part()).join(Task, Task.id == Run.task_id)
    if task_id is not None:
        query = query.where(Run.task_id == task_id)
    if statuses:
        query = query.where(Run.status.in_(statuses))
    if before is not None:
        query = query.where(Run.id < before)
    rows = await session.execute(query.order_by(Run.id.desc()).limit(limit + 1))
    page, has_more = cut_page(rows.all(), limit)
    changes = await count_changes(session, [run.id for run, *_ in page])
    return [
        ListedRun(**dict(summarise_run(*row)), changes=changes.get(row[0].id, RunChanges()))
        for row in page
    ], has_more


async def count_runs(session: AsyncSession, task_id: UUID | None) -> dict[RunStatus, int]:
    """Return how many runs have each status, of one task or of all."""
    query = select(Run.status, func.count()).group_by(Run.status)
    if task_id is not None:
        query = query.where(Run.task_id == task_id)
    return dict((await session.execute(query)).all())


async def read_run(session: AsyncSession, run_id: UUID) -> RunOut:
    """Return everything about a run but its log.

    Raises:
        ApiError: 404 if there's no such run.
    """
    trigger_user, cancel_user, original = aliased(User), aliased(User), aliased(Run)
    row = (
        await session.execute(
            select(
                Run,
                Task,
                was_rolled_back_in_part(),
                trigger_user.display_name,
                cancel_user.display_name,
                original,
                File.original_name,
                Source,
            )
            .join(Task, Task.id == Run.task_id)
            .outerjoin(trigger_user, trigger_user.id == Run.triggered_by)
            .outerjoin(cancel_user, cancel_user.id == Run.cancelled_by)
            .outerjoin(original, original.id == Run.rerun_of_id)
            .outerjoin(File, File.id == Run.trigger_file_id)
            .outerjoin(Source, Source.id == Run.source_id)
            .where(Run.id == run_id)
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    if row is None:
        raise not_found("That run")
    run, task, is_partly_rolled_back, triggered_by, cancelled_by, rerun_of, trigger_file, source = (
        row
    )
    approval_id = await session.scalar(
        select(Approval.id).where(Approval.run_id == run_id, Approval.status == "pending")
    )
    rollback = await session.scalar(
        select(Rollback).where(Rollback.run_id == run_id).order_by(Rollback.id.desc()).limit(1)
    )
    return RunOut(
        **dict(summarise_run(run, task, is_partly_rolled_back)),
        triggered_by=triggered_by,
        cancelled_by=cancelled_by,
        rerun_of=RunRef.model_validate(rerun_of) if rerun_of else None,
        approval_id=approval_id,
        rollback=RollbackRef.model_validate(rollback) if rollback else None,
        trigger_file=trigger_file,
        source=SourceOut.model_validate(source) if source else None,
        summary=run.summary,
        titles=await read_titles(session),
    )


async def list_events(
    session: AsyncSession, run_id: UUID, *, after: int, limit: int
) -> tuple[Sequence[RunEvent], bool]:
    """Return part of a run's log in order, and whether there is more.

    Raises:
        ApiError: 404 if there's no such run.
    """
    if await session.scalar(select(Run.id).where(Run.id == run_id)) is None:
        raise not_found("That run")
    events = await session.scalars(
        select(RunEvent)
        .where(RunEvent.run_id == run_id, RunEvent.seq > after)
        .order_by(RunEvent.seq)
        .limit(limit + 1)
    )
    return cut_page(events.all(), limit)


async def get_status(session: AsyncSession, run_id: UUID) -> RunStatus:
    """Return a run's status.

    Raises:
        ApiError: 404 if there's no such run.
    """
    status = await session.scalar(select(Run.status).where(Run.id == run_id))
    if status is None:
        raise not_found("That run")
    return status


async def lock_run(session: AsyncSession, run_id: UUID) -> Run:
    """Return a run that nobody else changes until the transaction ends.

    Raises:
        ApiError: 404 if there's no such run.
    """
    # Not the strongest lock, so that rows that refer to the run can still be added.
    run = await session.scalar(select(Run).where(Run.id == run_id).with_for_update(key_share=True))
    if run is None:
        raise not_found("That run")
    return run


async def cancel_run(work: Work, run_id: UUID, cancelled_by: UUID) -> None:
    """Cancel a run, wherever it is (architecture §5.11).

    One that hasn't started is cancelled at once. One that is going is asked to stop before
    its next step. One that waits for approval is woken up to stop, and its approval is closed.
    Asking again changes nothing.

    Raises:
        ApiError: 404 if there's no such run, or 409 if it has finished.
    """
    run = await lock_run(work.session, run_id)
    if run.status not in ACTIVE_STATUSES:
        raise ApiError(409, "run_finished", "That run has already finished.")
    if run.cancel_requested_at is None:
        run.cancel_requested_at = datetime.now(UTC)
        run.cancelled_by = cancelled_by
    if run.status == "queued":
        run.status = "cancelled"
        run.finished_at = datetime.now(UTC)
        work.send("runs.dispatch", str(run.task_id))  # it may have been next in line
    elif run.status == "awaiting_approval":
        await cancel_approval(work.session, run_id)
        work.send("runs.resume", str(run_id))
    await work.session.flush()


async def cancel_waiting_runs(session: AsyncSession, task_id: UUID, cancelled_by: UUID) -> None:
    """Cancel a deleted task's runs that haven't started."""
    await session.execute(
        update(Run)
        .where(Run.task_id == task_id, Run.status == "queued")
        .values(
            status="cancelled",
            cancel_requested_at=func.now(),
            cancelled_by=cancelled_by,
            finished_at=func.now(),
        )
    )


async def rerun(work: Work, run_id: UUID, triggered_by: UUID) -> Run:
    """Queue a finished run again: the same file, or the web page as it is now.

    Raises:
        ApiError: 404 if there's no such run, or 409 if it hasn't finished or its task
            is deleted.
    """
    run = await work.session.get(Run, run_id)
    if run is None:
        raise not_found("That run")
    if run.status in ACTIVE_STATUSES:
        raise ApiError(409, "run_not_finished", "That run is still going.")
    task = await work.session.get_one(Task, run.task_id, with_for_update=True)
    if task.deleted_at is not None:
        raise ApiError(409, "task_deleted", "That run's task was deleted, so it can't run again.")
    return await create_run(work, run.task_id, "rerun", triggered_by=triggered_by, rerun_of=run)


async def get_source(session: AsyncSession, source_id: UUID) -> Source:
    """Return a source.

    Raises:
        ApiError: 404 if there's no such source.
    """
    source = await session.get(Source, source_id)
    if source is None:
        raise not_found("That source")
    return source
