"""Following, cancelling and re-running runs (spec 11)."""

from pathlib import PurePosixPath
from typing import Annotated
from urllib.parse import unquote, urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import FileResponse, StreamingResponse

from crud.runs import (
    cancel_run,
    count_runs,
    get_source,
    get_status,
    list_events,
    list_runs,
    read_run,
    rerun,
)
from dependencies import CurrentUser, RuntimeDep, WorkDep, require_role
from errors import not_found
from models import Source
from models.runs import RunStatus
from schema.base import PageSize
from schema.runs import RunEventList, RunEventOut, RunList, RunOut
from utils.files import resolve_inside_root, safe_name
from utils.run_stream import follow_run
from utils.sse import sse_response

MAX_EVENTS = 500  # one event can hold 20,000 characters of a tool's answer

router = APIRouter(tags=["Runs"], dependencies=[Depends(require_role("admin"))])


@router.get("/runs")
async def read_runs(
    work: WorkDep,
    task_id: UUID | None = None,
    status: Annotated[list[RunStatus], Query()] = [],  # noqa: B006 - FastAPI copies it
    before: UUID | None = None,
    limit: PageSize = 50,
) -> RunList:
    """List runs, newest first, optionally of one task or with some statuses."""
    runs, has_more = await list_runs(
        work.session, task_id=task_id, statuses=status, before=before, limit=limit
    )
    return RunList(
        runs=runs,
        counts=await count_runs(work.session, task_id),
        next=runs[-1].id if has_more else None,
    )


@router.get("/runs/{run_id}")
async def read_one_run(run_id: UUID, work: WorkDep) -> RunOut:
    """Return everything about a run but its log."""
    return await read_run(work.session, run_id)


@router.get("/runs/{run_id}/events")
async def read_run_events(
    run_id: UUID,
    work: WorkDep,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_EVENTS)] = MAX_EVENTS,
) -> RunEventList:
    """Return a run's log in order, from after an event the reader already has."""
    events, has_more = await list_events(work.session, run_id, after=after, limit=limit)
    return RunEventList(
        events=[RunEventOut.model_validate(event) for event in events],
        next=events[-1].seq if has_more else None,
    )


@router.get("/runs/{run_id}/stream", response_class=StreamingResponse)
async def stream_run(
    run_id: UUID,
    user: CurrentUser,
    work: WorkDep,
    runtime: RuntimeDep,
    last_event_id: Annotated[int, Header(ge=0)] = 0,
) -> StreamingResponse:
    """Send a run's log, then what happens as it happens, until the run has finished.

    Each stored event has its number as the event's id. A browser that reconnects sends the
    last one back, and gets those after it. Tokens of the model's answer have no number,
    because they aren't stored. The last event is called `end` and holds the run's status.
    """
    await get_status(work.session, run_id)
    return sse_response(follow_run(runtime, user, run_id, last_event_id))


@router.post("/runs/{run_id}/cancel")
async def cancel(run_id: UUID, user: CurrentUser, work: WorkDep) -> RunOut:
    """Cancel a run. One that is going stops after its current step."""
    await cancel_run(work, run_id, user.id)
    return await read_run(work.session, run_id)


@router.post("/runs/{run_id}/rerun", status_code=201)
async def run_again(run_id: UUID, user: CurrentUser, work: WorkDep) -> RunOut:
    """Queue a new run of the same file, or of the web page as it is now."""
    run = await rerun(work, run_id, user.id)
    return await read_run(work.session, run.id)


@router.get("/sources/{source_id}/snapshot", response_class=FileResponse)
async def download_snapshot(source_id: UUID, work: WorkDep, runtime: RuntimeDep) -> FileResponse:
    """Download exactly what a run read."""
    source = await get_source(work.session, source_id)
    path = resolve_inside_root(runtime.settings.files_root, source.snapshot_path)
    if not path.is_file():
        raise not_found("The copy of that source")
    return FileResponse(
        path,
        filename=_snapshot_name(source),
        # Never shown in the browser: a page's scripts would run as the admin who opened it.
        media_type="application/octet-stream",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


def _snapshot_name(source: Source) -> str:
    if source.kind == "file":
        return safe_name(source.origin_uri)
    address = urlsplit(source.origin_uri)
    name = PurePosixPath(unquote(address.path)).name or str(address.hostname)
    is_page = source.mime_type == "text/html" and not name.endswith((".html", ".htm"))
    return safe_name(f"{name}.html" if is_page else name)
