"""Rolling runs back (spec 10)."""

from uuid import UUID

from fastapi import APIRouter, Depends

from crud.rollbacks import cancel_rollback, confirm_rollback, read_rollback, request_rollback
from dependencies import CurrentUser, WorkDep, require_role
from schema.rollbacks import Confirmation, RollbackOut

router = APIRouter(tags=["Rollbacks"], dependencies=[Depends(require_role("admin"))])


@router.post("/runs/{run_id}/rollbacks", status_code=201)
async def request(run_id: UUID, user: CurrentUser, work: WorkDep) -> RollbackOut:
    """Plan a rollback. Read it again until its plan is there to confirm."""
    rollback = await request_rollback(work, run_id, user.id)
    return await read_rollback(work.session, rollback.id)


@router.get("/rollbacks/{rollback_id}")
async def read_one_rollback(rollback_id: UUID, work: WorkDep) -> RollbackOut:
    """Return a rollback with its plan, once it has one."""
    return await read_rollback(work.session, rollback_id)


@router.post("/rollbacks/{rollback_id}/confirm")
async def confirm(
    rollback_id: UUID, confirmation: Confirmation, user: CurrentUser, work: WorkDep
) -> RollbackOut:
    """Carry out the plan that was shown."""
    await confirm_rollback(work, rollback_id, confirmation.plan_digest, user.id)
    return await read_rollback(work.session, rollback_id)


@router.post("/rollbacks/{rollback_id}/cancel")
async def cancel(rollback_id: UUID, work: WorkDep) -> RollbackOut:
    """Drop a rollback that hasn't started."""
    await cancel_rollback(work, rollback_id)
    return await read_rollback(work.session, rollback_id)
