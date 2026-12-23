"""Uploading files, and the ones no task handles (spec 5)."""

import mimetypes
import sys
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from crud.files import ignore_file, list_files, record_upload
from dependencies import CurrentUser, RuntimeDep, WorkDep, require_role
from models import File
from models.tasks import FileStatus
from schema.base import Line
from schema.files import FileChange, FileList, FileOut
from utils.files import remove_upload, store_upload

router = APIRouter(prefix="/files", tags=["Files"], dependencies=[Depends(require_role("admin"))])


# The body is read here rather than by FastAPI, which would read all of it before looking at
# who is asking. `store_upload` has its own limit, with a message people can use.
@router.post("", status_code=201, response_model=FileOut, max_body_size=sys.maxsize)
async def upload_file(
    name: Annotated[Line, Query(description="What the file is called.")],
    request: Request,
    user: CurrentUser,
    work: WorkDep,
    runtime: RuntimeDep,
) -> File:
    """Store a file for a task to read. The request's body is the file itself."""
    await work.session.commit()  # an upload can take minutes; don't hold a connection for it
    root = runtime.settings.files_root
    stored = await store_upload(root, name, request.stream())
    try:
        # From the name, as the agent does: what a browser says depends on the computer.
        file = await record_upload(
            work.session, stored, mimetypes.guess_type(stored.name)[0], user.id
        )
        await work.session.commit()
    except BaseException:
        remove_upload(root, stored.path)
        raise
    return file


@router.get("")
async def read_files(work: WorkDep, status: FileStatus | None = None) -> FileList:
    """List files, newest first. `status=unhandled` gives those no task handles."""
    files = await list_files(work.session, status)
    return FileList(files=[FileOut.model_validate(file) for file in files])


@router.patch("/{file_id}", response_model=FileOut)
async def change_file(file_id: UUID, _: FileChange, work: WorkDep) -> File:
    """Ignore a file that no task handles."""
    return await ignore_file(work.session, file_id)
