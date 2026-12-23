"""Deciding what runs may do (spec 9)."""

from uuid import UUID

from fastapi import APIRouter, Depends

from crud.approvals import decide, list_approvals, read_approval
from dependencies import CurrentUser, RuntimeDep, WorkDep, require_role
from schema.approvals import ApprovalList, ApprovalOut, Decision
from schema.base import PageSize

router = APIRouter(
    prefix="/approvals", tags=["Approvals"], dependencies=[Depends(require_role("admin"))]
)


@router.get("")
async def read_approvals(
    work: WorkDep, before: UUID | None = None, limit: PageSize = 50
) -> ApprovalList:
    """List every approval that waits for a decision, then closed ones, newest first."""
    approvals, has_more = await list_approvals(work.session, before=before, limit=limit)
    return ApprovalList(approvals=approvals, next=approvals[-1].id if has_more else None)


@router.get("/{approval_id}")
async def read_one_approval(approval_id: UUID, work: WorkDep, runtime: RuntimeDep) -> ApprovalOut:
    """Return an approval with what each of its changes would do."""
    return await read_approval(work.session, runtime.settings.files_root, approval_id)


@router.post("/{approval_id}/decisions")
async def decide_operation(
    approval_id: UUID, decision: Decision, user: CurrentUser, work: WorkDep, runtime: RuntimeDep
) -> ApprovalOut:
    """Approve or reject one change, or say what to do instead.

    The run goes on once every change is decided.
    """
    await decide(work, approval_id, decision, user.id)
    return await read_approval(work.session, runtime.settings.files_root, approval_id)
