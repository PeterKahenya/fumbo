"""Recording and finding files (spec 5)."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from errors import ApiError, not_found
from models import File
from models.tasks import FileStatus
from utils.files import StoredFile

MAX_LISTED_FILES = 200  # the watched folder can hold any number that no task handles


async def record_upload(
    session: AsyncSession, stored: StoredFile, mime_type: str | None, uploaded_by: UUID
) -> File:
    """Record an upload. It counts as handled: it was made for a task."""
    file = File(
        origin="upload",
        path=stored.path,
        original_name=stored.name,
        sha256=stored.sha256,
        size_bytes=stored.size_bytes,
        mime_type=mime_type,
        status="handled",
        uploaded_by=uploaded_by,
    )
    session.add(file)
    await session.flush()
    return file


async def list_files(session: AsyncSession, status: FileStatus | None) -> Sequence[File]:
    """Return the newest files, optionally only those with one status."""
    query = select(File).order_by(File.discovered_at.desc(), File.id.desc()).limit(MAX_LISTED_FILES)
    if status is not None:
        query = query.where(File.status == status)
    return (await session.scalars(query)).all()


async def ignore_file(session: AsyncSession, file_id: UUID) -> File:
    """Set aside a file that no task handles.

    Raises:
        ApiError: 404 if there's no such file, or 409 if a task handles it.
    """
    file = await session.get(File, file_id, with_for_update=True)
    if file is None:
        raise not_found("That file")
    if file.status not in ("unhandled", "ignored"):
        raise ApiError(409, "file_not_unhandled", "A task already handles that file.")
    file.status = "ignored"
    await session.flush()
    return file
