"""Runs, as admins follow and look back on them (spec 11)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models.runs import RunEventType, RunStatus, RunTrigger, SourceKind


class RunTask(BaseModel):
    """The task a run belongs to. Its name and the run's number are what people call the run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    is_deleted: bool


class RunSummary(BaseModel):
    """A run, as lists show it."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task: RunTask
    number: int
    trigger: RunTrigger
    status: RunStatus
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    cancel_requested_at: datetime | None
    error: str | None


class RunList(BaseModel):
    """Runs, newest first."""

    runs: list[RunSummary]
    next: UUID | None
    """Pass it as `before` to get the next page; empty on the last."""


class RunRef(BaseModel):
    """Another run of the same task."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int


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
    """The admin's email, for one-off runs and re-runs."""
    cancelled_by: str | None
    rerun_of: RunRef | None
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
