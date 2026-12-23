"""Uploads, and files found in the watched folder."""

from datetime import datetime
from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from models.tasks import FileStatus
from schema.base import Body
from utils.files import WATCHED_FOLDER


def _inside_watched(path: str) -> str | None:
    inside = PurePosixPath(path)
    if not inside.is_relative_to(WATCHED_FOLDER):
        return None
    return str(inside.relative_to(WATCHED_FOLDER))


class FileOut(BaseModel):
    """A file Fumbo knows about."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: Annotated[str, Field(validation_alias="original_name")]
    watched_path: Annotated[
        str | None, BeforeValidator(_inside_watched), Field(validation_alias="path")
    ]
    """Where it is in the watched folder, as a task's pattern sees it."""
    size_bytes: int
    mime_type: str | None
    status: FileStatus
    discovered_at: datetime


class FileList(BaseModel):
    """Files, newest first."""

    files: list[FileOut]


class FileChange(Body):
    """Set aside a file that no task handles."""

    status: Literal["ignored"]
