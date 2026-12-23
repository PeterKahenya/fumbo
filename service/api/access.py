"""Choosing which explorers see which tables (spec 12)."""

from uuid import UUID

from fastapi import APIRouter, Depends

from crud.access import list_explorers, read_access, replace_access
from dependencies import CurrentUser, WorkDep, require_role
from schema.access import AccessChange, AccessList, ExplorerAccess

router = APIRouter(prefix="/access", tags=["Access"], dependencies=[Depends(require_role("admin"))])


@router.get("")
async def read_all_access(work: WorkDep) -> AccessList:
    """List every active explorer with the tables they were given."""
    return AccessList(explorers=await list_explorers(work.session))


@router.get("/{user_id}")
async def read_explorers_access(user_id: UUID, work: WorkDep) -> ExplorerAccess:
    """Return the tables an explorer was given."""
    return await read_access(work.session, user_id)


@router.put("/{user_id}")
async def replace_explorers_access(
    user_id: UUID, change: AccessChange, user: CurrentUser, work: WorkDep
) -> ExplorerAccess:
    """Give an explorer exactly these tables, besides those open to every explorer."""
    await replace_access(work.session, user_id, change.table_ids, user.id)
    return await read_access(work.session, user_id)
