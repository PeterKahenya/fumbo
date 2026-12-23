"""Runs, as admins follow and look back on them (spec 11)."""

from datetime import datetime
from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models import Task
from models.runs import RollbackStatus, RunEventType, RunStatus, RunTrigger, SourceKind


class RunTask(BaseModel):
    """The task a run belongs to."""

    id: UUID
    name: str
    is_deleted: bool

    @classmethod
    def of(cls, task: Task) -> Self:
        """Describe a stored task."""
        return cls(id=task.id, name=task.name, is_deleted=task.deleted_at is not None)


class RunName(BaseModel):
    """What people call a run: its task's name and its number."""

    id: UUID
    task: RunTask
    number: int


class RunChanges(BaseModel):
    """How much a run changed, in rows, and in changes to the structure of tables."""

    inserted: int = 0
    updated: int = 0
    deleted: int = 0
    already_stored: int = 0
    """Rows it read that were there already."""
    structure: int = 0


class RunSummary(RunName):
    """A run, as lists show it."""

    trigger: RunTrigger
    status: RunStatus
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    cancel_requested_at: datetime | None
    error: str | None
    is_partly_rolled_back: bool
    """Some of what it did is undone, and some stays because later runs need it."""


class ListedRun(RunSummary):
    """A run with how much it changed."""

    changes: RunChanges


class RunList(BaseModel):
    """Runs, newest first."""

    runs: list[ListedRun]
    counts: dict[RunStatus, int]
    """How many runs have each status, whichever were asked for. One without any is left out."""
    next: UUID | None
    """Pass it as `before` to get the next page; empty on the last."""


class RunRef(BaseModel):
    """Another run of the same task."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int


class RollbackRef(BaseModel):
    """A run's latest rollback."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: RollbackStatus


class SourceOut(BaseModel):
    """What a run read."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: SourceKind
    origin_uri: str
    mime_type: str | None
    size_bytes: int
    sections: list[Any]
    """Each section's `index`, `title` and `pages`."""
    retrieved_at: datetime


class TableTitles(BaseModel):
    """The readable names of a table and its columns."""

    title: str
    columns: dict[str, str]


class RunOut(RunSummary):
    """Everything about a run but its log."""

    triggered_by: str | None
    """The admin, for runs someone asked for."""
    cancelled_by: str | None
    rerun_of: RunRef | None
    approval_id: UUID | None
    """The approval it waits for."""
    rollback: RollbackRef | None
    trigger_file: str | None
    source: SourceOut | None
    summary: dict[str, Any] | None
    titles: dict[str, TableTitles]
    """Readable names by stored name, because the log holds what the agent wrote."""


class RunEventOut(BaseModel):
    """An entry of a run's log."""

    model_config = ConfigDict(from_attributes=True)

    seq: int
    type: RunEventType
    payload: dict[str, Any]
    created_at: datetime


class RunEventList(BaseModel):
    """Part of a run's log, in order."""

    events: list[RunEventOut]
    next: int | None
    """Pass it as `after` to read on; empty at the end of the log so far."""
