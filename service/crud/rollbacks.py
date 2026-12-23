"""Asking for rollbacks, and confirming or dropping them (architecture §5.10)."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from crud.runs import ACTIVE_STATUSES, lock_run
from errors import ApiError, not_found
from models import Rollback, Run, Task, User
from models.runs import RollbackStatus
from runtime import Work
from schema.rollbacks import RollbackOut
from schema.runs import RunName, RunTask

OPEN_STATUSES: frozenset[RollbackStatus] = frozenset(
    {"planning", "awaiting_confirmation", "running"}
)


async def request_rollback(work: Work, run_id: UUID, requested_by: UUID) -> Rollback:
    """Ask the agent what rolling back a run would undo. Nothing is changed until it's confirmed.

    Raises:
        ApiError: 404 if there's no such run. 409 if it's still going, is rolled back already,
            or has a rollback that is open.
    """
    run = await lock_run(work.session, run_id)  # so two admins can't open two
    if run.status in ACTIVE_STATUSES:
        raise ApiError(409, "run_not_finished", "That run is still going. Cancel it first.")
    if run.status == "rolled_back":
        raise ApiError(409, "already_rolled_back", "That run is already rolled back.")
    is_open = select(Rollback.id).where(
        Rollback.run_id == run_id, Rollback.status.in_(OPEN_STATUSES)
    )
    if await work.session.scalar(is_open.limit(1)) is not None:
        raise ApiError(409, "rollback_open", "A rollback of that run is already open.")
    rollback = Rollback(run_id=run_id, requested_by=requested_by)
    work.session.add(rollback)
    await work.session.flush()
    work.send("runs.plan_rollback", str(rollback.id))
    return rollback


async def read_rollback(session: AsyncSession, rollback_id: UUID) -> RollbackOut:
    """Return a rollback with its plan.

    Raises:
        ApiError: 404 if there's no such rollback.
    """
    requester, confirmer = aliased(User), aliased(User)
    row = (
        await session.execute(
            select(Rollback, Run, Task, requester.display_name, confirmer.display_name)
            .join(Run, Run.id == Rollback.run_id)
            .join(Task, Task.id == Run.task_id)
            .outerjoin(requester, requester.id == Rollback.requested_by)
            .outerjoin(confirmer, confirmer.id == Rollback.confirmed_by)
            .where(Rollback.id == rollback_id)
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    if row is None:
        raise not_found("That rollback")
    rollback, run, task, requested_by, confirmed_by = row
    return RollbackOut(
        id=rollback.id,
        run=RunName(id=run.id, task=RunTask.of(task), number=run.number),
        status=rollback.status,
        plan=rollback.plan,
        plan_digest=_digest(rollback.plan) if rollback.plan else None,
        requested_by=requested_by,
        requested_at=rollback.requested_at,
        confirmed_by=confirmed_by,
        confirmed_at=rollback.confirmed_at,
        started_at=rollback.started_at,
        finished_at=rollback.finished_at,
        error=rollback.error,
    )


def _digest(plan: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


async def confirm_rollback(
    work: Work, rollback_id: UUID, plan_digest: str, confirmed_by: UUID
) -> None:
    """Have the agent carry out a plan, if it's still the one the admin saw.

    The status stays as it is until the agent starts, once no run of the task is going.

    Raises:
        ApiError: 404 if there's no such rollback. 409 if it isn't waiting to be confirmed, or
            its plan has changed.
    """
    rollback = await _lock_rollback(work.session, rollback_id)
    if rollback.status != "awaiting_confirmation" or rollback.confirmed_at is not None:
        raise ApiError(409, "rollback_not_waiting", "That rollback isn't waiting for a yes.")
    if _digest(rollback.plan or {}) != plan_digest:
        raise ApiError(
            409, "plan_changed", "What this rollback would undo has changed. Look again."
        )
    rollback.confirmed_by = confirmed_by
    rollback.confirmed_at = datetime.now(UTC)
    await work.session.flush()
    work.send("runs.rollback", str(rollback_id))


async def cancel_rollback(work: Work, rollback_id: UUID) -> None:
    """Drop a rollback that hasn't started.

    Raises:
        ApiError: 404 if there's no such rollback, or 409 if it has started or is over.
    """
    rollback = await _lock_rollback(work.session, rollback_id)
    if rollback.status not in {"planning", "awaiting_confirmation"}:
        raise ApiError(409, "rollback_started", "That rollback has already started or finished.")
    rollback.status = "cancelled"
    rollback.finished_at = datetime.now(UTC)
    await work.session.flush()
    if rollback.confirmed_at is not None:
        run = await work.session.get_one(Run, rollback.run_id)
        work.send("runs.dispatch", str(run.task_id))  # a run may be waiting for it


async def _lock_rollback(session: AsyncSession, rollback_id: UUID) -> Rollback:
    rollback = await session.get(Rollback, rollback_id, with_for_update=True)
    if rollback is None:
        raise not_found("That rollback")
    return rollback
