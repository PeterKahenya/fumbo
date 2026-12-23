"""Starting, finding, cancelling and re-running runs (spec 5, 11)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from crud.approvals import cancel_approval
from errors import ApiError, not_found
from models import DataColumn, DataTable, File, Run, RunEvent, Source, Task, User
from models.runs import RunStatus, RunTrigger
from runtime import Work
from schema.runs import RunOut, RunRef, RunSummary, RunTask, SourceOut, TableTitles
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


def _summary(run: Run, task: Task) -> RunSummary:
    columns = {name: getattr(run, name) for name in RunSummary.model_fields if name != "task"}
    return RunSummary(
        task=RunTask(id=task.id, name=task.name, is_deleted=task.deleted_at is not None), **columns
    )


async def list_runs(
    session: AsyncSession,
    *,
    task_id: UUID | None,
    statuses: Sequence[RunStatus],
    before: UUID | None,
    limit: int,
) -> tuple[list[RunSummary], bool]:
    """Return a page of runs, newest first, and whether there are more.

    Args:
        session: The database session.
        task_id: Only runs of this task.
        statuses: Only runs with one of these; empty means any.
        before: Only runs made before this one.
        limit: The most runs to return.
    """
    query = select(Run, Task).join(Task, Task.id == Run.task_id)
    if task_id is not None:
        query = query.where(Run.task_id == task_id)
    if statuses:
        query = query.where(Run.status.in_(statuses))
    if before is not None:
        query = query.where(Run.id < before)
    rows = await session.execute(query.order_by(Run.id.desc()).limit(limit + 1))
    page, has_more = cut_page(rows.all(), limit)
    return [_summary(run, task) for run, task in page], has_more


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
                trigger_user.email,
                cancel_user.email,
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
    run, task, triggered_by, cancelled_by, rerun_of, trigger_file, source = row
    return RunOut(
        **dict(_summary(run, task)),
        triggered_by=triggered_by,
        cancelled_by=cancelled_by,
        rerun_of=RunRef.model_validate(rerun_of) if rerun_of else None,
        trigger_file=trigger_file,
        source=SourceOut.model_validate(source) if source else None,
        summary=run.summary,
        titles=await _read_titles(session),
    )


async def _read_titles(session: AsyncSession) -> dict[str, TableTitles]:
    """Return every table's readable names by stored name, removed ones too."""
    # A name can be used again after a removal; the newest use of it comes last and wins.
    titles: dict[str, TableTitles] = {}
    names: dict[UUID, str] = {}
    for table_id, name, title in await session.execute(
        select(DataTable.id, DataTable.name, DataTable.title).order_by(
            DataTable.removed_at.asc().nulls_last()
        )
    ):
        titles[name] = TableTitles(title=title, columns={})
        names[table_id] = name
    for table_id, name, title in await session.execute(
        select(DataColumn.table_id, DataColumn.name, DataColumn.title).order_by(
            DataColumn.removed_at.asc().nulls_last()
        )
    ):
        titles[names[table_id]].columns[name] = title
    return titles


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


async def _lock_run(session: AsyncSession, run_id: UUID) -> Run:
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
    run = await _lock_run(work.session, run_id)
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
