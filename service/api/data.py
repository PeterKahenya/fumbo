"""Extracted rows and where they came from (spec 10, 13)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from fastapi import Query as QueryParam

from api.allowed import Allowed
from crud.data import answer_query, read_rows, read_run_rows
from crud.provenance import read_provenance
from crud.runs import get_status
from dependencies import CurrentUser, RuntimeDep, WorkDep, require_role
from schema.data import ProvenanceOut, RowPage, RunRows
from schema.widgets import Query, QueryResult

MAX_ROWS = 200
MAX_LATEST_ROWS = 50
MAX_ROW_ID = 2**63 - 1

router = APIRouter(tags=["Data"])


@router.post("/data/query")
async def query_data(
    query: Query, allowed: Allowed, work: WorkDep, runtime: RuntimeDep
) -> QueryResult:
    """Return figures from one table, for a chart that isn't saved yet."""
    return await answer_query(work.session, runtime, allowed, query)


@router.get("/data/{table_id}/rows")
async def read_table_rows(
    table_id: UUID,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
    before: Annotated[int | None, QueryParam(ge=1, le=MAX_ROW_ID)] = None,
    limit: Annotated[int, QueryParam(ge=1, le=MAX_ROWS)] = 50,
) -> RowPage:
    """Return part of a table, the last stored rows first."""
    return await read_rows(work.session, runtime, allowed, table_id, before=before, limit=limit)


@router.get("/data/{table_id}/rows/{row_id}/provenance")
async def read_values_provenance(
    table_id: UUID,
    row_id: Annotated[int, Path(ge=0, le=MAX_ROW_ID)],
    column_id: UUID,
    user: CurrentUser,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
) -> ProvenanceOut:
    """Say which run stored a value, what it read, and where in that the value was."""
    return await read_provenance(work.session, runtime, user, allowed, table_id, row_id, column_id)


@router.get("/runs/{run_id}/rows", dependencies=[Depends(require_role("admin"))])
async def read_rows_of_run(
    run_id: UUID,
    allowed: Allowed,
    work: WorkDep,
    runtime: RuntimeDep,
    limit: Annotated[int, QueryParam(ge=1, le=MAX_LATEST_ROWS)] = 10,
) -> RunRows:
    """Return the latest rows a run stored, the table it wrote to last first."""
    await get_status(work.session, run_id)
    return RunRows(tables=await read_run_rows(work.session, runtime, allowed, run_id, limit))
