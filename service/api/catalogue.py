"""Finding extracted tables and reading about them (spec 13)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from api.allowed import Allowed
from crud.access import require_table
from crud.catalogue import read_table, search_tables, summarise_tables
from dependencies import CurrentUser, RuntimeDep, WorkDep, require_role
from schema.catalogue import TableChange, TableList, TableOut

MAX_QUERY_CHARS = 200

router = APIRouter(prefix="/catalogue", tags=["Catalogue"])


@router.get("")
async def read_catalogue(
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
    q: Annotated[str, Query(max_length=MAX_QUERY_CHARS)] = "",
    task_id: UUID | None = None,
) -> TableList:
    """List the tables the user may see: those that match, or those a task fills."""
    found = await search_tables(work.session, allowed, q)
    tables = await summarise_tables(work.session, runtime, user, found)
    if task_id is not None:
        tables = [t for t in tables if any(task.id == task_id for task in t.filled_by)]
    return TableList(tables=tables)


@router.get("/{table_id}")
async def read_one_table(
    table_id: UUID, user: CurrentUser, allowed: Allowed, work: WorkDep, runtime: RuntimeDep
) -> TableOut:
    """Return a table with its columns and the tables it's related to."""
    return await read_table(work.session, runtime, user, allowed, table_id)


@router.patch("/{table_id}", dependencies=[Depends(require_role("admin"))])
async def change_table(
    table_id: UUID,
    change: TableChange,
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
) -> TableOut:
    """Open a table to every explorer, or keep it to those who are given access."""
    require_table(allowed, table_id).visibility = change.visibility
    await work.session.flush()
    return await read_table(work.session, runtime, user, allowed, table_id)
