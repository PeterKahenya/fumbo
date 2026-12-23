"""Extraction tasks: what to read, when, and what to tell the agent (spec 5)."""

from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Annotated, Any
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from models.runs import RunStatus
from models.tasks import TaskSource, TriggerKind
from schema.base import Body, Change, Line, Prose, check_line
from utils.schedule import check_timezone, next_time

MAX_LOCATION_CHARS = 2000


def _check_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        is_web_address = parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        is_web_address = False
    if not is_web_address:
        raise ValueError("Give a full web address, starting with http:// or https://.")
    return url


def _check_pattern(pattern: str) -> str:
    path = PurePosixPath(pattern)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Give a pattern inside the watched folder, such as cbk/*.pdf.")
    if pattern.endswith("/"):
        raise ValueError("Say which files in the folder, such as cbk/*.pdf.")
    return pattern


def _check_cron(cron: str) -> str:
    next_time(cron, "UTC", datetime.now(UTC))
    return cron


type _Location = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=MAX_LOCATION_CHARS),
    AfterValidator(check_line),
]
type WebAddress = Annotated[_Location, AfterValidator(_check_url)]
type WatchPattern = Annotated[_Location, AfterValidator(_check_pattern)]
type Cron = Annotated[Line, AfterValidator(_check_cron)]
type TimeZone = Annotated[str, AfterValidator(check_timezone)]


class NewTask(Body):
    """A task to create.

    Only the fields that belong to its source and trigger may be given: a file has an
    `upload_id` or a `source_path`, a web page a `source_url`, files that arrive a
    `watch_pattern`, and a recurring task a `cron`, read in its `timezone`.
    """

    name: Line
    description: Prose = ""
    source: TaskSource
    upload_id: UUID | None = None
    source_path: _Location | None = None
    """Relative to the files root."""
    source_url: WebAddress | None = None
    watch_pattern: WatchPattern | None = None
    """A glob inside the watched folder, such as `cbk/*.pdf`."""
    trigger: TriggerKind
    cron: Cron | None = None
    timezone: TimeZone = "UTC"
    special_instructions: Prose = ""


class TaskChange(Change):
    """What to change about a task. What belonged to its old source or trigger is dropped."""

    name: Line | None = None
    description: Prose | None = None
    source: TaskSource | None = None
    upload_id: UUID | None = None
    source_path: _Location | None = None
    source_url: WebAddress | None = None
    watch_pattern: WatchPattern | None = None
    trigger: TriggerKind | None = None
    cron: Cron | None = None
    timezone: TimeZone | None = None
    special_instructions: Prose | None = None
    is_enabled: bool | None = None
    """Whether its schedule or arriving files start it."""


class LatestRun(BaseModel):
    """How a task last went."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int
    status: RunStatus


class UploadRef(BaseModel):
    """The upload a task reads."""

    id: UUID
    name: str


class TaskSummary(BaseModel):
    """A task, as the list shows it."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str
    source: TaskSource
    upload: UploadRef | None = None
    source_path: str | None
    source_url: str | None
    watch_pattern: str | None
    trigger: TriggerKind
    cron: str | None
    timezone: str
    next_run_at: datetime | None
    is_enabled: bool
    latest_run: LatestRun | None = None
    table_count: int = 0
    """How many tables its runs have filled."""


class TaskList(BaseModel):
    """Every task that isn't deleted, by name."""

    tasks: list[TaskSummary]


class TaskOut(TaskSummary):
    """Everything about a task."""

    special_instructions: str
    created_by: str | None = None
    created_at: datetime
    updated_at: datetime


_SOURCE_FIELDS: dict[TaskSource, tuple[str, ...]] = {
    "file": ("upload_id", "source_path"),
    "web_page": ("source_url",),
    "watched": ("watch_pattern",),
}
_MISSING = {
    "file": ("source_path", "Upload a file, or say where it is."),
    "web_page": ("source_url", "Give the page's web address."),
    "watched": ("watch_pattern", "Say which files this task handles."),
}


def merge_task(current: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Apply changes to a task's fields, dropping what its new source or trigger can't use.

    Args:
        current: The task's fields as they are.
        changes: The fields to change.

    Returns:
        The task's fields as they would be, still to be checked.
    """
    merged = current | changes
    kept = _SOURCE_FIELDS[merged["source"]]
    if merged["source"] == "file" and changes.keys() & set(kept):
        kept = tuple(changes.keys() & set(kept))  # an upload takes the place of a path
    stale = {field for fields in _SOURCE_FIELDS.values() for field in fields} - set(kept)
    if merged["trigger"] != "recurring":
        stale.add("cron")
    return merged | dict.fromkeys(stale - changes.keys())


def task_problems(task: dict[str, Any]) -> dict[str, str]:
    """Check that a task's fields go together, as the database also does.

    Returns:
        What to fix in each field; empty if nothing.
    """
    source, trigger = task["source"], task["trigger"]
    problems = {}
    if (trigger == "file_arrival") != (source == "watched"):
        problems["trigger"] = (
            "Files that arrive start their task when they arrive, and other sources can't."
        )
    given = [field for field in _SOURCE_FIELDS[source] if task[field] is not None]
    if not given:
        field, problem = _MISSING[source]
        problems[field] = problem
    elif len(given) > 1:
        problems["source_path"] = "Give an upload or a path, not both."
    for fields in _SOURCE_FIELDS.values():
        for field in fields:
            if field not in _SOURCE_FIELDS[source] and task[field] is not None:
                problems[field] = "This doesn't go with the source you chose."
    if trigger == "recurring" and task["cron"] is None:
        problems["cron"] = "Say when this task runs."
    if trigger != "recurring" and task["cron"] is not None:
        problems["cron"] = "Only a recurring task has a schedule."
    return problems
